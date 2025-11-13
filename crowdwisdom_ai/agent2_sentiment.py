import json
import re
import os
from dotenv import load_dotenv
from crewai import Flow, Tool, Guardrail
from litellm import OpenAI
import ast

load_dotenv()
api_key = os.getenv("LITELLM_API_KEY")

llm = OpenAI(api_key=api_key, model="gpt-4o-mini")

# Step 1: Define helper functions

def extract_tickers(text):
    """Extract $TICKER symbols from tweet"""
    return re.findall(r"\$\w+", text)

def safe_parse_json(llm_output):
    """Parse JSON safely, fallback to ast.literal_eval"""
    try:
        return json.loads(llm_output)
    except:
        return ast.literal_eval(llm_output)

def analyze_tweet(tweet_content):
    """Use LLM to get sentiment, subject, tickers, and direction"""
    prompt = f"""
You are a financial sentiment analyzer.
Analyze the following tweet and provide a JSON with:
- sentiment: positive, negative, neutral
- subject: brief topic
- tickers: financial symbols mentioned
- direction: bullish, bearish, neutral for each ticker
Tweet: "{tweet_content}"
Return only JSON.
"""
    response = llm(prompt)
    return safe_parse_json(response)

# Step 2: Define CrewAI Tool

class SentimentAnalyzer(Tool):
    name = "sentiment_analyzer"
    
    def run(self, input_data: dict):
        results = []
        for user in input_data.get('users', []):
            user_results = {"username": user["username"], "tweets": []}
            for tweet in user.get("tweets", []):
                analysis = analyze_tweet(tweet["content"])
                user_results["tweets"].append({
                    "tweet_id": tweet["id"],
                    "content": tweet["content"],
                    "analysis": analysis
                })
            results.append(user_results)
        return results

# Step 3: Define Guardrails

class JSONGuardrail(Guardrail):
    """
    Ensures the output of the analyzer is a list of dicts with username and tweets.
    """
    def validate(self, output):
        if not isinstance(output, list):
            raise ValueError("Output must be a list")
        for user in output:
            if "username" not in user or "tweets" not in user:
                raise ValueError("Each user must have 'username' and 'tweets'")
        return True

# Step 4: Create Flow

flow = Flow(
    name="Agent2_Sentiment_Analyzer",
    tools=[SentimentAnalyzer()],
    guardrails=[JSONGuardrail()]
)

# Step 5: Run Flow

if __name__ == "__main__":
    # Load Agent1 JSON output
    with open("tweets_collected.json", "r") as f:
        input_data = json.load(f)
    
    # Run CrewAI Flow
    output = flow.run(tool_name="sentiment_analyzer", input_data=input_data)
    
    # Save analyzed output
    with open("tweets_analyzed.json", "w") as f:
        json.dump(output, f, indent=4)
    
    print("Agent2 processing complete. Output saved to tweets_analyzed.json")
