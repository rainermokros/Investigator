"""
Scheduler to queue all unique option contracts with >20 DTE at 9:35 ET.
Runs via cron: 35 14 * * * /path/to/schedule_935_et.py  (9:35 ET = 14:35 UTC)
"""

import sys
sys.path.insert(0, '/home/bigballs/project/bot/v6')

from datetime import datetime
import logging

from v6.data.ib_request_queue import IBRequestQueue
from v6.config import get_settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def main():
    """Queue all unique option contracts with DTE > 20."""
    logger.info("=" * 60)
    logger.info("9:35 ET SCHEDULER: Queueing option contracts with >20 DTE")
    logger.info("=" * 60)
    
    settings = get_settings()
    queue = IBRequestQueue(settings.DATABASE_URL)
    
    # Get all unique option contracts from Delta Lake with >20 DTE
    import polars as pl
    from datetime import timedelta
    
    # Read option snapshots to find unique contracts
    df = pl.read_delta('data/lake/option_snapshots')
    
    # Parse expiry to calculate DTE
    df = df.with_columns([
        pl.col('expiry').str.strptime(pl.Date, '%Y%m%d').alias('expiry_date')
    ])
    
    # Calculate DTE
    today = datetime.now().date()
    df = df.with_columns([
        (pl.col('expiry_date') - pl.lit(today)).dt.days().alias('dte')
    ])
    
    # Filter: DTE > 20
    df_gt20 = df.filter(pl.col('dte') > 20)
    
    # Get unique contracts (symbol, strike, expiry, right)
    unique_contracts = df_gt20.select([
        'symbol', 'strike', 'expiry', 'right', 'dte'
    ]).unique()
    
    logger.info(f"Found {len(unique_contracts)} unique contracts with DTE > 20")
    
    # Queue each contract for consulting
    queued = 0
    for contract in unique_contracts.to_pandas().itertuples():
        try:
            # Create request for consulting (not trading)
            req = IBRequest(
                request_type='option_contract_consult',
                symbol=contract.symbol,
                params={
                    'strike': contract.strike,
                    'expiry': contract.expiry,
                    'right': contract.right,
                    'dte': contract.dte
                }
            )
            
            queue.add(req, priority=1)  # Lower priority for consulting
            queued += 1
            
        except Exception as e:
            logger.error(f"Error queuing contract {contract.symbol} {contract.strike}: {e}")
    
    logger.info(f"✓ Queued {queued} option contracts for consulting")
    logger.info("=" * 60)

if __name__ == '__main__':
    main()
