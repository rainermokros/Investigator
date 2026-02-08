#!/usr/bin/env python
"""Test SPY option chains to find valid contracts."""
import asyncio
from ib_async import IB, Stock
from loguru import logger


async def main():
    ib = IB()
    try:
        ib.connect('127.0.0.1', 4002, clientId=100)

        # Get SPY stock contract
        stock = Stock('SPY', 'SMART', 'USD')
        qualified = await ib.qualifyContractsAsync(stock)
        logger.info(f'✓ Qualified SPY: {qualified[0]}')

        # Get option chain parameters
        chains = ib.reqSecDefOptParamsAsync(qualified[0].conId)
        logger.info(f'\nFound {len(chains)} chain(s) for SPY')

        for chain in chains:
            logger.info(f'\n=== {chain.exchange} ===')
            logger.info(f'Trading Class: {chain.tradingClass}')
            logger.info(f'Expirations: {len(chain.expirations)}')
            logger.info(f'Strikes: {len(chain.strikes)}')
            logger.info(f'First 5 expirations: {chain.expirations[:5]}')

        await ib.disconnect()

    except Exception as e:
        logger.error(f'Error: {e}', exc_info=True)


if __name__ == '__main__':
    asyncio.run(main())
