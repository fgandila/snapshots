#!/usr/bin/env python3
"""
Test script to analyze missing addresses from historical snapshots
"""

import os
import asyncio
from google.cloud import bigquery
from google.oauth2 import service_account

# Set up BigQuery client
credentials = service_account.Credentials.from_service_account_file(
    os.environ['GOOGLE_APPLICATION_CREDENTIALS']
)
client = bigquery.Client(credentials=credentials, project=credentials.project_id)

# Sample of missing addresses
missing_addresses = [
    "erd1lhnwc2qqe0wjn24a2hvaxrwkglsp9px4laeyesn3ap26ufgmnkyqzf2pf4",
    "erd1prxhycdhxx346ewcdsau0rrn2vutffx533cjrhcf2ycgx2pldcgss0g0nf",
    "erd1hpk3qq62nmcyz5j7fs8gnrsk8qwxg7vruev6056pdh3928kamdcsrmkcu6"
]

async def analyze_missing_addresses():
    """Analyze why addresses are missing from historical snapshot"""
    print("🔍 Analyzing Missing Addresses from Historical Snapshot")
    print("=" * 60)
    
    epoch_end = "2025-09-08 23:59:59"
    
    for address in missing_addresses:
        print(f"\n📍 Analyzing: {address}")
        print("-" * 50)
        
        # Check current balance
        current_query = f"""
        SELECT token, balance, timestamp
        FROM bigquery-public-data.crypto_multiversx_mainnet_eu.accountsesdt
        WHERE address = '{address}' 
          AND (token = 'UTK-2f80e9' OR token LIKE 'SUTK-ba35f3%' OR token = 'HUTK-4fa4b2')
          AND CAST(balance AS NUMERIC) > 0
        ORDER BY token
        """
        
        print("1. Current balances:")
        try:
            results = client.query(current_query).result()
            current_found = False
            for row in results:
                current_found = True
                print(f"   ✅ {row.token}: {row.balance} (last updated: {row.timestamp})")
            
            if not current_found:
                print("   ❌ No current positive balances found")
        except Exception as e:
            print(f"   Error: {e}")
        
        # Check historical transactions around epoch
        historical_query = f"""
        SELECT token, balance, timestamp
        FROM bigquery-public-data.crypto_multiversx_mainnet_eu.accountsesdthistory
        WHERE address = '{address}' 
          AND (token = 'UTK-2f80e9' OR token LIKE 'SUTK-ba35f3%' OR token = 'HUTK-4fa4b2')
        ORDER BY timestamp DESC
        LIMIT 10
        """
        
        print("\n2. Recent historical transactions:")
        try:
            results = client.query(historical_query).result()
            historical_found = False
            transactions_before_epoch = 0
            transactions_after_epoch = 0
            
            for row in results:
                historical_found = True
                is_before_epoch = str(row.timestamp) <= epoch_end
                status = "📅 Before epoch" if is_before_epoch else "📅 After epoch"
                
                if is_before_epoch:
                    transactions_before_epoch += 1
                else:
                    transactions_after_epoch += 1
                
                print(f"   {status} | {row.token}: {row.balance} at {row.timestamp}")
            
            if not historical_found:
                print("   ❌ No historical transactions found")
            else:
                print(f"\n   📊 Summary: {transactions_before_epoch} before epoch, {transactions_after_epoch} after epoch")
                
        except Exception as e:
            print(f"   Error: {e}")
        
        # Check what our current historical query would return
        our_query = f"""
        WITH historical_balances_before_epoch AS (
            SELECT 
                address,
                token,
                balance,
                timestamp,
                ROW_NUMBER() OVER (PARTITION BY address, token ORDER BY timestamp DESC, CAST(balance AS NUMERIC) DESC) as rn
            FROM bigquery-public-data.crypto_multiversx_mainnet_eu.accountsesdthistory
            WHERE address = '{address}'
              AND (token = 'UTK-2f80e9' OR token LIKE 'SUTK-ba35f3%' OR token = 'HUTK-4fa4b2')
              AND timestamp <= '{epoch_end}'
        )
        SELECT 
            address,
            token,
            balance,
            timestamp
        FROM historical_balances_before_epoch
        WHERE rn = 1
          AND CAST(balance AS NUMERIC) > 0
        ORDER BY token
        """
        
        print("\n3. Our historical query result:")
        try:
            results = client.query(our_query).result()
            our_found = False
            for row in results:
                our_found = True
                print(f"   ✅ {row.token}: {row.balance} at {row.timestamp}")
            
            if not our_found:
                print("   ❌ Our query returns no results - THIS IS THE PROBLEM!")
                
        except Exception as e:
            print(f"   Error: {e}")

if __name__ == "__main__":
    asyncio.run(analyze_missing_addresses()) 