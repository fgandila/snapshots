#!/usr/bin/env python3
import json
import asyncio
import datetime
import aiohttp
import argparse
from google.cloud import bigquery
from google.oauth2 import service_account
import os
from asyncio import Semaphore
from multiversx_sdk import ProxyNetworkProvider, Address, Token
from config import (
    UTK_TOKEN, SUTK_TOKEN, HUTK_TOKEN, UTKFARM_TOKENS, XEXCHANGE_TOKENS, METASTAKING_FARM_TOKENS
)

# Load guild data for unbound token mapping
def load_guild_data():
    """Load guild data with unbound token mappings"""
    try:
        with open('utk_guilds_data.json', 'r') as f:
            return json.load(f)
    except Exception as e:
        print(f"Warning: Could not load guild data: {e}")
        return {}

# Global guild data
GUILD_DATA = load_guild_data()

async def get_current_network_info():
    """Get current network information for snapshot metadata"""
    
    try:
        async with aiohttp.ClientSession() as session:
            # Get current block info
            url = "https://gateway.multiversx.com/network/status/0"
            async with session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    return {
                        'current_round': data.get('data', {}).get('status', {}).get('erd_current_round'),
                        'current_epoch': data.get('data', {}).get('status', {}).get('erd_epoch_number'),
                        'current_block_timestamp': data.get('data', {}).get('status', {}).get('erd_block_timestamp')
                    }
    except Exception as e:
        print(f"Warning: Could not fetch network info: {e}")
    
    return None

async def get_epoch_timestamp_range(client, epoch):
    """
    Get the timestamp range for a specific epoch from the blocks table
    """
    epoch_query = f"""
    SELECT 
        MIN(timestamp) as epoch_start,
        MAX(timestamp) as epoch_end
    FROM bigquery-public-data.crypto_multiversx_mainnet_eu.blocks
    WHERE epoch = {epoch}
    """
    
    print(f"Getting timestamp range for epoch {epoch}...")
    query_job = client.query(epoch_query)
    results = query_job.result()
    
    for row in results:
        return row.epoch_start, row.epoch_end
    
    return None, None

async def get_token_holders_from_bigquery(epoch=None):
    """
    Fetch UTK balances for snapshot from a specific epoch
    Args:
        epoch (int, optional): Specific epoch to fetch data for. If None, fetches latest data.
    """    
    try:
        # Initialize BigQuery client
        service_account_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
        if service_account_path and os.path.exists(service_account_path):
            credentials = service_account.Credentials.from_service_account_file(service_account_path)
            client = bigquery.Client(credentials=credentials)
        else:
            client = bigquery.Client()
        
        print(f"Connecting to BigQuery...")
        
        # Determine which table and approach to use
        if epoch is not None:
            # For historical snapshots, use accountsesdthistory with balance reconstruction
            table_name = "accountsesdthistory"
            epoch_start, epoch_end = await get_epoch_timestamp_range(client, epoch)
            if not epoch_start or not epoch_end:
                print(f"Warning: No blocks found for epoch {epoch}, fetching latest data instead")
                epoch = None
                table_name = "accountsesdt"
            else:
                print(f"Using historical reconstruction for epoch {epoch} (end: {epoch_end})")
        else:
            # For current snapshots, use accountsesdt directly
            table_name = "accountsesdt"
            print("Using current balances from accountsesdt")
        
        # Get current network info for snapshot metadata
        network_info = await get_current_network_info()
        
        # Extract all unique unbound tokens from guild data
        unbound_tokens = []
        if GUILD_DATA:
            unbound_tokens_set = set()
            for guild_info in GUILD_DATA.values():
                unbound_token = guild_info.get('unbound_token', '')
                if unbound_token:
                    unbound_tokens_set.add(unbound_token)
            unbound_tokens = list(unbound_tokens_set)
            
        # Build dynamic SELECT clauses for UTKFARM tokens
        utkfarm_conditions = []
        for i, token in enumerate(UTKFARM_TOKENS):
            utkfarm_conditions.append(f"COALESCE(SUM(CASE WHEN token = '{token}' THEN CAST(balance AS NUMERIC) ELSE 0 END), 0) as utkfarm_{i+1}")
        
        utkfarm_select = ", ".join(utkfarm_conditions)
        
        # Build dynamic SELECT clauses for unbound tokens
        unbound_select = ""
        if unbound_tokens:
            unbound_conditions = []
            for i, token in enumerate(unbound_tokens):
                unbound_conditions.append(f"COALESCE(SUM(CASE WHEN token = '{token}' THEN CAST(balance AS NUMERIC) ELSE 0 END), 0) as unbound_{i+1}")
            unbound_select = ", ".join(unbound_conditions)
        
        # Build dynamic SELECT clauses for XExchange tokens
        xexchange_conditions = []
        for i, token in enumerate(XEXCHANGE_TOKENS):
            xexchange_conditions.append(f"COALESCE(SUM(CASE WHEN token = '{token}' THEN CAST(balance AS NUMERIC) ELSE 0 END), 0) as xexchange_{i+1}")
        
        xexchange_select = ", ".join(xexchange_conditions)
        
        # Build dynamic SELECT clauses for metastaking tokens
        metastaking_conditions = []
        for i, token in enumerate(METASTAKING_FARM_TOKENS):
            metastaking_conditions.append(f"COALESCE(SUM(CASE WHEN token = '{token}' THEN CAST(balance AS NUMERIC) ELSE 0 END), 0) as metastaking_{i+1}")
        
        metastaking_select = ", ".join(metastaking_conditions)
        
        # Build the main query based on whether we're doing historical reconstruction
        unbound_select_clause = f", {unbound_select}" if unbound_select else ""
        
        if epoch is not None:
            # Historical reconstruction query using accountsesdthistory
            main_query = f"""
            WITH historical_balances_before_epoch AS (
                SELECT 
                    address,
                    token,
                    balance,
                    timestamp,
                    ROW_NUMBER() OVER (PARTITION BY address, token ORDER BY timestamp DESC, CAST(balance AS NUMERIC) DESC) as rn
                FROM bigquery-public-data.crypto_multiversx_mainnet_eu.{table_name}
                WHERE (token = '{UTK_TOKEN}' 
                   OR token LIKE '{SUTK_TOKEN}%'
                   OR token = '{HUTK_TOKEN}'
                   OR token IN ({', '.join([f"'{token}'" for token in UTKFARM_TOKENS])})
                   {"OR token IN (" + ', '.join([f"'{token}'" for token in unbound_tokens]) + ")" if unbound_tokens else ""}
                   OR token IN ({', '.join([f"'{token}'" for token in XEXCHANGE_TOKENS])})
                   OR token IN ({', '.join([f"'{token}'" for token in METASTAKING_FARM_TOKENS])}))
                   AND address NOT LIKE 'erd1qqqqqqqqqqqq%'
                   AND timestamp <= '{epoch_end}'
            ),
            current_balances AS (
                SELECT 
                    address,
                    token,
                    balance
                FROM historical_balances_before_epoch
                WHERE rn = 1
                    AND CAST(balance AS NUMERIC) > 0
            )
            SELECT 
                address,
                COALESCE(MAX(CASE WHEN token = '{UTK_TOKEN}' THEN balance ELSE NULL END), '0') as UTK,
                COALESCE(SUM(CASE WHEN token LIKE '{SUTK_TOKEN}%' THEN CAST(balance AS NUMERIC) ELSE 0 END), 0) as SUTK,
                COALESCE(MAX(CASE WHEN token = '{HUTK_TOKEN}' THEN balance ELSE NULL END), '0') as HUTK,
                {utkfarm_select}{unbound_select_clause},
                {xexchange_select},
                {metastaking_select}
            FROM current_balances
            GROUP BY address
            HAVING 
                CAST(COALESCE(MAX(CASE WHEN token = '{UTK_TOKEN}' THEN balance ELSE NULL END), '0') AS NUMERIC) > 0
                OR COALESCE(SUM(CASE WHEN token LIKE '{SUTK_TOKEN}%' THEN CAST(balance AS NUMERIC) ELSE 0 END), 0) > 0
                OR CAST(COALESCE(MAX(CASE WHEN token = '{HUTK_TOKEN}' THEN balance ELSE NULL END), '0') AS NUMERIC) > 0
                OR ({' OR '.join([f'utkfarm_{i+1} > 0' for i in range(len(UTKFARM_TOKENS))])})
                {"OR (" + ' OR '.join([f'unbound_{i+1} > 0' for i in range(len(unbound_tokens))]) + ")" if unbound_tokens else ""}
                OR ({' OR '.join([f'xexchange_{i+1} > 0' for i in range(len(XEXCHANGE_TOKENS))])})
                OR ({' OR '.join([f'metastaking_{i+1} > 0' for i in range(len(METASTAKING_FARM_TOKENS))])})
            ORDER BY CAST(COALESCE(MAX(CASE WHEN token = '{UTK_TOKEN}' THEN balance ELSE NULL END), '0') AS NUMERIC) DESC
            """
        else:
            # Current balances query using accountsesdt
            main_query = f"""
        SELECT 
            address,
            COALESCE(MAX(CASE WHEN token = '{UTK_TOKEN}' THEN balance ELSE NULL END), '0') as UTK,
            COALESCE(SUM(CASE WHEN token LIKE '{SUTK_TOKEN}%' THEN CAST(balance AS NUMERIC) ELSE 0 END), 0) as SUTK,
            COALESCE(MAX(CASE WHEN token = '{HUTK_TOKEN}' THEN balance ELSE NULL END), '0') as HUTK,
                {utkfarm_select}{unbound_select_clause},
            {xexchange_select},
            {metastaking_select}
            FROM bigquery-public-data.crypto_multiversx_mainnet_eu.{table_name}
        WHERE (token = '{UTK_TOKEN}' 
           OR token LIKE '{SUTK_TOKEN}%'
           OR token = '{HUTK_TOKEN}'
           OR token IN ({', '.join([f"'{token}'" for token in UTKFARM_TOKENS])})
               {"OR token IN (" + ', '.join([f"'{token}'" for token in unbound_tokens]) + ")" if unbound_tokens else ""}
           OR token IN ({', '.join([f"'{token}'" for token in XEXCHANGE_TOKENS])})
           OR token IN ({', '.join([f"'{token}'" for token in METASTAKING_FARM_TOKENS])}))
               AND address NOT LIKE 'erd1qqqqqqqqqqqq%'
        GROUP BY address
        HAVING 
            CAST(COALESCE(MAX(CASE WHEN token = '{UTK_TOKEN}' THEN balance ELSE NULL END), '0') AS NUMERIC) > 0
            OR COALESCE(SUM(CASE WHEN token LIKE '{SUTK_TOKEN}%' THEN CAST(balance AS NUMERIC) ELSE 0 END), 0) > 0
            OR CAST(COALESCE(MAX(CASE WHEN token = '{HUTK_TOKEN}' THEN balance ELSE NULL END), '0') AS NUMERIC) > 0
            OR ({' OR '.join([f'utkfarm_{i+1} > 0' for i in range(len(UTKFARM_TOKENS))])})
                {"OR (" + ' OR '.join([f'unbound_{i+1} > 0' for i in range(len(unbound_tokens))]) + ")" if unbound_tokens else ""}
            OR ({' OR '.join([f'xexchange_{i+1} > 0' for i in range(len(XEXCHANGE_TOKENS))])})
            OR ({' OR '.join([f'metastaking_{i+1} > 0' for i in range(len(METASTAKING_FARM_TOKENS))])})
        ORDER BY CAST(COALESCE(MAX(CASE WHEN token = '{UTK_TOKEN}' THEN balance ELSE NULL END), '0') AS NUMERIC) DESC
        """
        
        print(f"Executing the query{f' for epoch {epoch}' if epoch is not None else ''}...")
        
        # Execute the query
        query_job = client.query(main_query)
        results = query_job.result()
        
        # Process results
        holders = []
        utk_holders_count = 0
        sutk_holders_count = 0
        hutk_holders_count = 0
        utkfarm_counts = [0] * len(UTKFARM_TOKENS)
        xexchange_counts = [0] * len(XEXCHANGE_TOKENS)
        metastaking_counts = [0] * len(METASTAKING_FARM_TOKENS)
        
        for row in results:
            # Skip smart contracts
            if row.address.startswith('erd1qqqqqqqqqqqqq'):
                continue
                
            # Set guild balances dictionary (only non-zero balances)
            guild_balances = {}
            # Add UTKFARM tokens
            for i, token in enumerate(UTKFARM_TOKENS):
                balance = getattr(row, f'utkfarm_{i+1}', 0)
                if balance > 0:
                    guild_balances[token] = str(balance)
                    utkfarm_counts[i] += 1
            
            # Add unbound tokens
            for i, token in enumerate(unbound_tokens):
                balance = getattr(row, f'unbound_{i+1}', 0)
                if balance > 0:
                    guild_balances[token] = str(balance)
            
            # Set farm balances dictionary (only non-zero balances)
            farms_balances = {}
            for i, token in enumerate(XEXCHANGE_TOKENS):
                balance = getattr(row, f'xexchange_{i+1}', 0)
                if balance > 0:
                    farms_balances[token] = str(balance)
                    xexchange_counts[i] += 1
            
            # Set metastaking farm balances dictionary (only non-zero balances)
            metastaking_balances = {}
            for i, token in enumerate(METASTAKING_FARM_TOKENS):
                balance = getattr(row, f'metastaking_{i+1}', 0)
                if balance > 0:
                    metastaking_balances[token] = str(balance)
                    metastaking_counts[i] += 1
            

            
            holder = {
                'address': row.address,
                'UTK': row.UTK,
                'SUTK': str(row.SUTK),
                'HUTK': row.HUTK,
                'GUILDS': guild_balances,
                'FARMS': farms_balances,
                'METASTAKING': metastaking_balances,
                'OTHER': {}
            }
            
            holders.append(holder)
            
            # Count holders with each token
            if int(row.UTK) > 0:
                utk_holders_count += 1
            if row.SUTK > 0:
                sutk_holders_count += 1
            if int(row.HUTK) > 0:
                hutk_holders_count += 1
        
        print(f"\n=== Results ===")
        print(f"Total holders found: {len(holders)}")
        print(f"{utk_holders_count} UTK holders")
        print(f"{sutk_holders_count} SUTK holders")
        print(f"{hutk_holders_count} HUTK holders")
        for i, token in enumerate(UTKFARM_TOKENS):
            print(f"    {token}: {utkfarm_counts[i]} holders")
        for i, token in enumerate(XEXCHANGE_TOKENS):
            print(f"    {token}: {xexchange_counts[i]} holders")
        for i, token in enumerate(METASTAKING_FARM_TOKENS):
            print(f"    {token}: {metastaking_counts[i]} holders")
        
        return holders, network_info
        
    except Exception as e:
        print(f"Error querying: {e}")
        return [], None



async def fetch_metastaking_data(metastaking_holders, metastaking_tokens):
    """
    Fetch data information for metastaking tokens.
    This is done after the BigQuery snapshot.
    """
    print(f"\nFetching nonce information for metastaking tokens...")
    
    try:
        
        proxy = ProxyNetworkProvider("https://gateway.multiversx.com")
        
        # Load the main snapshot file to update it directly
        try:
            with open('utk_snapshot_raw_data.json', 'r') as f:
                all_holders = json.load(f)
        except FileNotFoundError:
            print("  utk_snapshot_raw_data.json not found!")
            return
        
        # Concurrency settings
        MAX_CONCURRENT_REQUESTS = 100  # Conservative to avoid rate limiting
        semaphore = Semaphore(MAX_CONCURRENT_REQUESTS)
        
        async def fetch_address_esdt_data(address: str, semaphore: Semaphore):
            """Fetch ESDT data for a single address, filtering for metastaking tokens only"""
            async with semaphore:
                try:
                    # Get all ESDTs using the existing do_get_generic method
                    esdt_response = proxy.do_get_generic(f"address/{address}/esdt")
                    esdt_data = esdt_response.to_dictionary()
                    
                    found_tokens = {}
                    esdts = esdt_data.get('esdts', {})
                    
                    # Filter for metastaking tokens only - much more efficient
                    metastaking_count = 0
                    for token_key, token_data in esdts.items():
                        # Extract the base token identifier (without nonce)
                        token_parts = token_key.split('-')
                        if len(token_parts) >= 2:
                            base_token = f"{token_parts[0]}-{token_parts[1]}"
                            
                            if base_token in metastaking_tokens:
                                nonce = token_data.get('nonce', '0')
                                balance = token_data.get('balance', '0')
                                
                                if int(balance) > 0:
                                    found_tokens[token_key] = {
                                        'balance': balance,
                                        'nonce': str(nonce),
                                        'full_identifier': token_key
                                    }
                                    metastaking_count += 1
                    
                    if metastaking_count > 0:
                        # Log significant metastaking token findings
                        print(f"      Address {address}: Found {metastaking_count} metastaking tokens")
                    
                    return address, found_tokens
                    
                except Exception as e:
                    print(f"      Error fetching ESDT data for {address}: {e}")
                    # Log error but continue processing other addresses
                    return address, {}
        
        # Process metastaking holders concurrently
        
        # Create tasks for concurrent processing
        tasks = []
        for holder in metastaking_holders:
            address = holder['address']
            task = fetch_address_esdt_data(address, semaphore)
            tasks.append(task)
        
        # Execute all tasks concurrently
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results and update the main snapshot
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                print(f"    Error processing holder {i+1}: {result}")
                continue
                
            address, esdt_data = result
            
            # Find the corresponding holder in the main snapshot
            main_holder = None
            for holder in all_holders:
                if holder['address'] == address:
                    main_holder = holder
                    break
            
            if main_holder:
                metastaking_section = None
                for holder in metastaking_holders:
                    if holder['address'] == address:
                        metastaking_section = holder.get('METASTAKING', {})
                        break
                
                if metastaking_section:
                    # For each metastaking token, find nonce information
                    for token_identifier, balance in metastaking_section.items():
                        print(f"    Processing metastaking token: {token_identifier} with balance: {balance}")
                        
                        # Look for tokens with matching identifier in ESDT data
                        found_tokens = []
                        for token_key, token_data in esdt_data.items():
                            if token_key.startswith(f"{token_identifier}-"):
                                found_tokens.append(token_data)
                        
                        # Update the metastaking section with nonce information
                        if found_tokens:
                            # If multiple nonces found, use the one with highest balance
                            best_token = max(found_tokens, key=lambda x: int(x['balance']))
                            main_holder['METASTAKING'][token_identifier] = {
                                'balance': best_token['balance'],
                                'nonce': best_token['nonce'],
                                'full_identifier': best_token['full_identifier']
                            }
                            print(f"      Found nonce: {best_token['nonce']} for {token_identifier}")
                        else:
                            # Fallback: keep original balance, mark as no nonce found
                            main_holder['METASTAKING'][token_identifier] = {
                                'balance': balance,
                                'nonce': None,
                                'full_identifier': token_identifier
                            }
                            print(f"      No nonce found for {token_identifier}")
        
        print(f"  Completed fetching for metastaking tokens")
        
        # Save the updated snapshot back to the same file
        with open('utk_snapshot_raw_data.json', 'w') as f:
            json.dump(all_holders, f, indent=2)
        print(f"  Updated utk_snapshot_raw_data.json with nonce information")
        
    except Exception as e:
        print(f"Error when trying to fetch metastaking data: {e}")

async def run(epoch=None):
    """
    Main function to fetch and save snapshot data
    Args:
        epoch (int, optional): Specific epoch to fetch data for. If None, fetches latest data.
    """    
    epoch_info = f" for epoch {epoch}" if epoch is not None else ""
    holders, network_info = await get_token_holders_from_bigquery(epoch)
    
    # Extract all guild tokens from holders (for metadata)
    all_guild_tokens = set()
    if holders:
        for holder in holders:
            all_guild_tokens.update(holder.get('GUILDS', {}).keys())
    
    if holders:
        # Step 1: Save initial BigQuery snapshot
        with open('utk_snapshot_raw_data.json', 'w') as f:
            json.dump(holders, f, indent=2)
        
        print(f"Initial snapshot saved: {len(holders)} holders")
        
        # Fetch nonce information for metastaking tokens
        # Extract holders with metastaking tokens from current snapshot
        metastaking_holders = []
        if holders:
            for holder in holders:
                if holder.get('METASTAKING'):
                    metastaking_holders.append(holder)
            print(f"Found {len(metastaking_holders)} holders with metastaking tokens")
        
        if metastaking_holders:
            await fetch_metastaking_data(metastaking_holders, METASTAKING_FARM_TOKENS)
        else:
            print("No holders with metastaking tokens found")
        
        # Step 3: Create and save snapshot metadata
        snapshot_info = {
            'snapshot_timestamp': datetime.datetime.now().isoformat(),
            'network_info': network_info,
            'epoch': epoch if epoch is not None else 'latest',
        'total_holders': len(holders) if holders else 0,
            'tokens_included': {
                'utk': UTK_TOKEN,
                'sutk': SUTK_TOKEN,
                'hutk': HUTK_TOKEN,
            'guild_tokens': sorted(list(all_guild_tokens)),
                'xexchange_tokens': XEXCHANGE_TOKENS,
                'metastaking_farm_tokens': METASTAKING_FARM_TOKENS
            },
            'data_source': 'bigquery-public-data.crypto_multiversx_mainnet_eu.accountsesdt',
        }
        
        with open('utk_snapshot_info.json', 'w') as f:
            json.dump(snapshot_info, f, indent=2)
        
        print(f"Total holders saved: {len(holders) if holders else 0}")
        print(f"Snapshot with nonces: utk_snapshot_raw_data.json")
        print(f"Metadata saved to: utk_snapshot_info.json")
        
        # Show statistics
        if holders:
            # Calculate total supply retrieved
            total_utk_supply = sum(int(holder['UTK']) for holder in holders)
            total_staked_utk_supply = sum(int(holder['SUTK']) for holder in holders)
            total_hutk_supply = sum(int(holder['HUTK']) for holder in holders)
            
        # Calculate guild balances (UTKFARM and unbound tokens combined)
        guild_supplies = {}
            
        # Calculate all tokens in GUILDS section (both UTKFARM and unbound tokens)
        all_guild_tokens = set()
        for holder in holders:
            all_guild_tokens.update(holder.get('GUILDS', {}).keys())
            
        for token in all_guild_tokens:
                total = sum(int(holder['GUILDS'].get(token, '0')) for holder in holders)
                guild_supplies[token] = total
            
            # Calculate farms balances
                xexchange_supplies = {}
        for token in XEXCHANGE_TOKENS:
                total = sum(int(holder['FARMS'].get(token, '0')) for holder in holders)
                xexchange_supplies[token] = total
            
            # Calculate metastaking farm balances
                metastaking_supplies = {}
        for token in METASTAKING_FARM_TOKENS:
                total = 0
                for holder in holders:
                    metastaking_data = holder['METASTAKING'].get(token)
                    if metastaking_data:
                        if isinstance(metastaking_data, dict):
                            # New format with nonce information
                            total += int(metastaking_data.get('balance', '0'))
                        else:
                            # Old format (string balance)
                            total += int(metastaking_data)
                    else:
                        # No metastaking tokens
                        pass
                metastaking_supplies[token] = total
            
                print(f"Total UTK supply retrieved for snapshots: {total_utk_supply}")
                print(f"Total SUTK supply retrieved for snapshots: {total_staked_utk_supply}")
                print(f"Total HUTK supply retrieved for snapshots: {total_hutk_supply}")
                print(f"Guild balances (UTKFARM and UTKUNBND):")
                print(f"  Found {len(all_guild_tokens)} unique guild tokens")
        for token in sorted(all_guild_tokens):
                supply = guild_supplies.get(token, 0)
                if supply > 0:
                    print(f"  {token}: {supply}")
                elif token not in guild_supplies:
                    print(f"  WARNING: {token} not found in guild_supplies!")
                print(f"XExchange balance for each token:")
        for token in XEXCHANGE_TOKENS:
                print(f"  {token}: {xexchange_supplies[token]}")
                print(f"Metastaking balance for each token:")
        for token in METASTAKING_FARM_TOKENS:
                print(f"  {token}: {metastaking_supplies[token]}")

    else:
        print("No holders found in dataset!")

if __name__ == "__main__":
    
    parser = argparse.ArgumentParser(description='Fetch UTK governance snapshot data from BigQuery')
    parser.add_argument('--epoch', type=int, help='Specific epoch to fetch data for (optional)')
    
    args = parser.parse_args()
    
    if args.epoch:
        print(f"Fetching snapshot data for epoch {args.epoch}")
    else:
        print("Fetching latest snapshot data")
    
    asyncio.run(run(args.epoch)) 