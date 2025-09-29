#!/usr/bin/env python3
"""
Create snapshot metadata for existing snapshot file
"""

import json
import datetime
import asyncio
import aiohttp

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
                        'current_timestamp': data.get('data', {}).get('status', {}).get('erd_current_timestamp')
                    }
    except Exception as e:
        print(f"Warning: Could not fetch network info: {e}")
    
    return None

async def create_snapshot_info():
    """Create snapshot metadata for existing snapshot file"""
    
    # Load existing snapshot to get holder count
    try:
        with open('utk_snapshot_raw_data.json', 'r') as f:
            snapshot_data = json.load(f)
        total_holders = len(snapshot_data)
        print(f"Found existing snapshot with {total_holders} holders")
    except Exception as e:
        print(f"Error loading existing snapshot: {e}")
        return
    
    # Get current network info
    network_info = await get_current_network_info()
    
    # Token identifiers
    UTK_TOKEN = 'UTK-2f80e9'
    SUTK_TOKEN = 'SUTK-ba35f3'
    HUTK_TOKEN = 'HUTK-4fa4b2'
    
    XEXCHANGE_TOKENS = [
        'UTKWEGLD-c960d1',
        'UTKWEGLDF-5b9d50', 
        'UTKWEGLDFL-ba26d2'
    ]
    
    METASTAKING_FARM_TOKENS = [
        'METAUTK-291e0e',
        'METAUTKLK-e6a445',
        'METAUTKLK-112f52'
    ]
    
    UTKFARM_TOKENS = [
        'UTKFARM-082ede', 'UTKFARM-113acc', 'UTKFARM-1b0beb', 'UTKFARM-1d2b16', 
        'UTKFARM-1e004c', 'UTKFARM-1fdca9', 'UTKFARM-21e146', 'UTKFARM-228058', 
        'UTKFARM-36308a', 'UTKFARM-3e01e4', 'UTKFARM-3fdc7f', 'UTKFARM-41c742', 
        'UTKFARM-48318a', 'UTKFARM-48a255', 'UTKFARM-49bd29', 'UTKFARM-675056', 
        'UTKFARM-761aad', 'UTKFARM-9994ce', 'UTKFARM-a2d86b', 'UTKFARM-a6c002', 
        'UTKFARM-ac1996', 'UTKFARM-c13985', 'UTKFARM-d24faa', 'UTKFARM-d9ed67', 
        'UTKFARM-e624bc', 'UTKFARM-ea56a3', 'UTKFARM-ec0707', 'UTKFARM-fb9f70'
    ]
    
    # Create snapshot metadata
    snapshot_info = {
        'snapshot_timestamp': datetime.datetime.now().isoformat(),
        'network_info': network_info,
        'total_holders': total_holders,
        'tokens_included': {
            'utk': UTK_TOKEN,
            'sutk': SUTK_TOKEN,
            'hutk': HUTK_TOKEN,
            'utkfarm_tokens': UTKFARM_TOKENS,
            'xexchange_tokens': XEXCHANGE_TOKENS,
            'metastaking_farm_tokens': METASTAKING_FARM_TOKENS
        },
        'data_source': 'bigquery-public-data.crypto_multiversx_mainnet_eu.accountsesdt',
        'notes': 'BigQuery data may have latency compared to current blockchain state',
        'validation_note': 'When validating this snapshot against current API data, expect differences due to BigQuery data latency and blockchain state changes since snapshot creation'
    }
    
    # Save metadata
    with open('snapshot_info.json', 'w') as f:
        json.dump(snapshot_info, f, indent=2)
    
    print(f"Snapshot metadata saved to: snapshot_info.json")
    print(f"Current network info: {network_info}")

if __name__ == "__main__":
    asyncio.run(create_snapshot_info()) 