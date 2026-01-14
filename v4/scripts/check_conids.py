#!/usr/bin/env python3
"""Check conIds of option positions."""
import asyncio
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from ib_async import IB
from v4.config.loader import load_config

async def check_conids():
    config = load_config()
    ib = IB()
    await ib.connectAsync(config.ib.host, config.ib.port, clientId=config.ib.client_id)
    await asyncio.sleep(2)

    print('Option positions with conIds:')
    print('-' * 60)
    for item in ib.portfolio():
        if 'Option' in str(type(item.contract)):
            print(f'{item.contract.symbol}: conId={item.contract.conId}, pos={item.position}, price=${item.marketPrice:.2f}')

    ib.disconnect()

asyncio.run(check_conids())
