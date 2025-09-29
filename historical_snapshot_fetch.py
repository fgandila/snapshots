#!/usr/bin/env python3
"""
Historical Snapshot Fetcher - Accurate epoch-based snapshots
Uses transaction history to reconstruct balances at specific epochs
"""

import asyncio
from google.cloud import bigquery
from google.oauth2 import service_account
import os
from config import UTK_TOKEN, SUTK_TOKEN, HUTK_TOKEN, UTKFARM_TOKENS, XEXCHANGE_TOKENS, METASTAKING_FARM_TOKENS

async def get_historical_token_holders(epoch, tokens):
    """
    Get accurate historical token holders by reconstructing balances from transaction history
    This is more accurate than filtering accountsesdt by timestamp
    """
    try:
        # Initialize BigQuery client
        service_account_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
        if service_account_path and os.path.exists(service_account_path):
            credentials = service_account.Credentials.from_service_account_file(service_account_path)
            client = bigquery.Client(credentials=credentials)
        else:
            client = bigquery.Client()
        
        print(f"Fetching historical snapshot for epoch {epoch} using transaction history...")
        
        # Get epoch timestamp range
        epoch_query = f"""
        SELECT 
            MIN(timestamp) as epoch_start,
            MAX(timestamp) as epoch_end
        FROM bigquery-public-data.crypto_multiversx_mainnet_eu.blocks
        WHERE epoch = {epoch}
        """
        
        query_job = client.query(epoch_query)
        results = query_job.result()
        
        epoch_start = epoch_end = None
        for row in results:
            epoch_start, epoch_end = row.epoch_start, row.epoch_end
            break
        
        if not epoch_start or not epoch_end:
            print(f"Error: No blocks found for epoch {epoch}")
            return []
        
        print(f"Epoch {epoch} range: {epoch_start} to {epoch_end}")
        
        # Create token list for query
        all_tokens = [UTK_TOKEN, SUTK_TOKEN, HUTK_TOKEN] + UTKFARM_TOKENS + XEXCHANGE_TOKENS + METASTAKING_FARM_TOKENS
        token_list = "', '".join(all_tokens)
        
        # Historical balance reconstruction query
        # This sums all transactions up to the epoch end timestamp
        historical_query = f"""
        WITH historical_transfers AS (
            SELECT 
                receiver as address,
                token,
                SUM(CAST(value AS NUMERIC)) as net_received
            FROM bigquery-public-data.crypto_multiversx_mainnet_eu.transfers
            WHERE token IN ('{token_list}')
                AND timestamp <= '{epoch_end}'
                AND receiver NOT LIKE 'erd1qqqqqqqqqqqq%'  -- Exclude contracts
            GROUP BY receiver, token
            
            UNION ALL
            
            SELECT 
                sender as address,
                token,
                -SUM(CAST(value AS NUMERIC)) as net_sent
            FROM bigquery-public-data.crypto_multiversx_mainnet_eu.transfers
            WHERE token IN ('{token_list}')
                AND timestamp <= '{epoch_end}'
                AND sender NOT LIKE 'erd1qqqqqqqqqqqq%'  -- Exclude contracts
            GROUP BY sender, token
        ),
        
        address_balances AS (
            SELECT 
                address,
                token,
                SUM(net_received) as balance
            FROM historical_transfers
            GROUP BY address, token
            HAVING SUM(net_received) > 0  -- Only positive balances
        )
        
        SELECT 
            address,
            COALESCE(MAX(CASE WHEN token = '{UTK_TOKEN}' THEN CAST(balance AS STRING) END), '0') as UTK,
            COALESCE(SUM(CASE WHEN token LIKE '{SUTK_TOKEN}%' THEN balance ELSE 0 END), 0) as SUTK,
            COALESCE(MAX(CASE WHEN token = '{HUTK_TOKEN}' THEN CAST(balance AS STRING) END), '0') as HUTK
        FROM address_balances
        WHERE token IN ('{UTK_TOKEN}', '{SUTK_TOKEN}', '{HUTK_TOKEN}')
        GROUP BY address
        HAVING 
            CAST(COALESCE(MAX(CASE WHEN token = '{UTK_TOKEN}' THEN CAST(balance AS STRING) END), '0') AS NUMERIC) > 0
            OR COALESCE(SUM(CASE WHEN token LIKE '{SUTK_TOKEN}%' THEN balance ELSE 0 END), 0) > 0
            OR CAST(COALESCE(MAX(CASE WHEN token = '{HUTK_TOKEN}' THEN CAST(balance AS STRING) END), '0') AS NUMERIC) > 0
        ORDER BY CAST(COALESCE(MAX(CASE WHEN token = '{UTK_TOKEN}' THEN CAST(balance AS STRING) END), '0') AS NUMERIC) DESC
        """
        
        print("Executing historical balance reconstruction query...")
        print("Note: This may take several minutes as it processes transaction history")
        
        query_job = client.query(historical_query)
        results = query_job.result()
        
        holders = []
        for row in results:
            holder = {
                'address': row.address,
                'UTK': row.UTK,
                'SUTK': str(row.SUTK),
                'HUTK': row.HUTK,
                'GUILDS': {},  # TODO: Add UTKFARM/unbound tokens
                'FARMS': {},   # TODO: Add XExchange tokens  
                'METASTAKING': {},  # TODO: Add metastaking tokens
                'OTHER': {}
            }
            holders.append(holder)
        
        print(f"Historical reconstruction complete: {len(holders)} holders found")
        return holders
        
    except Exception as e:
        print(f"Error in historical snapshot: {e}")
        return []

async def main():
    """Test the historical snapshot fetcher"""
    epoch = 1865
    holders = await get_historical_token_holders(epoch, [UTK_TOKEN, SUTK_TOKEN, HUTK_TOKEN])
    
    if holders:
        print(f"\n=== Historical Snapshot Results for Epoch {epoch} ===")
        print(f"Total holders: {len(holders)}")
        
        # Show top 5 holders
        print("\nTop 5 UTK holders:")
        for i, holder in enumerate(holders[:5]):
            print(f"  {i+1}. {holder['address']}: {holder['UTK']} UTK")
    else:
        print("No holders found or error occurred")

if __name__ == "__main__":
    asyncio.run(main()) 