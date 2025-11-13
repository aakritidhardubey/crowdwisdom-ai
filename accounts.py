import asyncio
from twscrape import API

async def setup():
    api = API()
    await api.pool.add_account('dha29996', 'Dha@29996', 'aakriti2144@gmail.com', 'PYHOMS@2144')
    print('Account added successfully')

if __name__ == "__main__":
    asyncio.run(setup())