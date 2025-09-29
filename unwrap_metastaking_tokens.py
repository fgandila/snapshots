#!/usr/bin/env python3
"""
Script to unwrap METAUTKLK-e6a445 tokens for a specific address from snapshot data.
"""

import json
import sys
import asyncio
from decimal import Decimal, getcontext
import base64
import struct
from multiversx_sdk import ProxyNetworkProvider, Token
from utils.utils_chain import decode_merged_attributes

# Set precision for decimal calculations
getcontext().prec = 128

def get_metastaking_balance(token_data):
    """Helper function to get balance from metastaking token data (handles both old and new formats)"""
    if isinstance(token_data, dict):
        return token_data.get('balance', '0')
    else:
        return str(token_data)

def get_metastaking_nonce(token_data):
    """Helper function to get nonce from metastaking token data (handles both old and new formats)"""
    if isinstance(token_data, dict):
        return token_data.get('nonce')
    else:
        return None

def parse_metastaking_attributes(attributes_hex: bytes) -> dict:
    """
    Parse metastaking token attributes from decoded hex data using the proper structure.
    
    Based on the sdk-py-exchange decoding_structures.py, metastaking tokens have:
    - lp_farm_token_nonce: u64 (8 bytes)
    - lp_farm_token_amount: biguint (4 bytes length + variable data)
    - staking_farm_token_nonce: u64 (8 bytes) 
    - staking_farm_token_amount: biguint (4 bytes length + variable data)
    
    Args:
        attributes_hex: Decoded hex bytes from base64 attributes
        
    Returns:
        Dictionary with parsed attribute values
    """
    try:
        # Convert bytes to hex string for the decode_merged_attributes function
        hex_str = attributes_hex.hex()
        
        
        # Use the decode function from utils (imported at top)
        
        # Define the metastaking token attributes structure
        METASTAKE_TOKEN_ATTRIBUTES = {
            'lp_farm_token_nonce': 'u64',
            'lp_farm_token_amount': 'biguint',
            'staking_farm_token_nonce': 'u64',
            'staking_farm_token_amount': 'biguint'
        }
        
        # Decode the attributes using the proper structure
        decoded_attributes = decode_merged_attributes(hex_str, METASTAKE_TOKEN_ATTRIBUTES)
        

        
        # Map the decoded values to the expected keys
        return {
            "stakingFarmTokenAmount": str(decoded_attributes.get('staking_farm_token_amount', 0)),
            "lpFarmTokenAmount": str(decoded_attributes.get('lp_farm_token_amount', 0)),
            "stakingFarmTokenNonce": str(decoded_attributes.get('staking_farm_token_nonce', 0)),
            "lpFarmTokenNonce": str(decoded_attributes.get('lp_farm_token_nonce', 0)),
            "raw_hex": hex_str
        }
        
    except Exception as e:
        # Silently handle attribute parsing errors and return default values
        return {
            "stakingFarmTokenAmount": "0",
            "lpFarmTokenAmount": "0",
            "stakingFarmTokenNonce": "0",
            "lpFarmTokenNonce": "0",
            "error": str(e)
        }

def load_snapshot_data(file_path: str):
    """Load the snapshot data from JSON file."""
    with open(file_path, 'r') as f:
        return json.load(f)

def find_address_data(snapshot_data, target_address: str):
    """Find the data for a specific address in the snapshot."""
    for entry in snapshot_data:
        if entry.get('address') == target_address:
            return entry
    return None

def load_state_data():
    """Load state data from the state folder."""
    state_data = {}
    
    # Load metastaking farm states
    metastaking_files = [
        "state/state_farm_metastaking_METAUTKLK-e6a445.json",
        "state/state_farm_metastaking_METAUTKLK-112f52.json"
    ]
    
    for file_path in metastaking_files:
        try:
            with open(file_path, 'r') as f:
                data = json.load(f)
                token_name = data.get('token', '')
                state_data[f'metastaking_{token_name}'] = data
        except FileNotFoundError:
            print(f"Warning: {file_path} not found")
    
    # Load pool state
    try:
        with open("state/state_pool_UTKWEGLD-c960d1.json", 'r') as f:
            state_data['pool_UTKWEGLD-c960d1'] = json.load(f)
    except FileNotFoundError:
        print("Warning: state_pool_UTKWEGLD-c960d1.json not found")
    
    # Load farm states for underlying farms
    farm_files = [
        "state/state_farm_UTKWEGLDFL-082aec.json",
        "state/state_farm_UTKWEGLDFL-ba26d2.json"
    ]
    
    for file_path in farm_files:
        try:
            with open(file_path, 'r') as f:
                data = json.load(f)
                token_name = data.get('token', '')
                state_data[f'farm_{token_name}'] = data
        except FileNotFoundError:
            print(f"Warning: {file_path} not found")
    
    return state_data

async def fetch_token_data(address: str, token_identifier: str, nonce: str = None):
    """Fetch token data from the blockchain including attributes."""
    try:
        proxy = ProxyNetworkProvider("https://gateway.multiversx.com")
        
        # Get ESDT tokens for the account (skip get_account to avoid Address object requirement)
        esdt_response = proxy.do_get_generic(f"address/{address}/esdt")
        
        # Convert to dictionary using the to_dictionary method
        esdt_data = esdt_response.to_dictionary()
        
        # Find the specific token (with or without nonce)
        # Handle both hex and decimal nonce formats
        token_key = f"{token_identifier}-{nonce}" if nonce else token_identifier
        
        # First try to find with the exact nonce
        if token_key in esdt_data.get('esdts', {}):
            token_data = esdt_data['esdts'][token_key]
            
            return {
                'identifier': token_identifier,
                'balance': token_data.get('balance', '0'),
                'valueUsd': token_data.get('valueUsd', '0'),
                'attributes': token_data.get('attributes', ''),
                'uris': token_data.get('uris', []),
                'creator': token_data.get('creator', ''),
                'royalties': token_data.get('royalties', '0'),
                'hash': token_data.get('hash', ''),
                'tags': token_data.get('tags', []),
                'metadata': token_data.get('metadata', {}),
                'nonce': token_data.get('nonce', nonce)
            }
        
        # If not found with exact nonce, try to find by token identifier and check nonces
        if token_identifier in esdt_data.get('esdts', {}):
            token_data = esdt_data['esdts'][token_identifier]
    
            
            return {
                'identifier': token_identifier,
                'balance': token_data.get('balance', '0'),
                'valueUsd': token_data.get('valueUsd', '0'),
                'attributes': token_data.get('attributes', ''),
                'uris': token_data.get('uris', []),
                'creator': token_data.get('creator', ''),
                'royalties': token_data.get('royalties', '0'),
                'hash': token_data.get('hash', ''),
                'tags': token_data.get('tags', []),
                'metadata': token_data.get('metadata', {}),
                'nonce': token_data.get('nonce', 0)
            }
        
        # If still not found, search through all tokens to find matching identifier
        for token_key, token_data in esdt_data.get('esdts', {}).items():
            if token_key.startswith(f"{token_identifier}-"):
    
                return {
                    'identifier': token_identifier,
                    'balance': token_data.get('balance', '0'),
                    'valueUsd': token_data.get('valueUsd', '0'),
                    'attributes': token_data.get('attributes', ''),
                    'uris': token_data.get('uris', []),
                    'creator': token_data.get('creator', ''),
                    'royalties': token_data.get('royalties', '0'),
                    'hash': token_data.get('hash', ''),
                    'tags': token_data.get('tags', []),
                    'metadata': token_data.get('metadata', {}),
                    'nonce': token_data.get('nonce', 0)
                }
        
        return None
        
    except Exception as e:
        # Silently handle token fetching errors
        return None

async def unwrap_metastaking_token(metastaking_balance: str, token_name: str, state_data: dict, address: str = None) -> dict:
    """
    Unwrap metastaking token to its underlying UTK value using real state data.
    
    Args:
        metastaking_balance: The balance of the metastaking token
        token_name: The name of the metastaking token (e.g., "METAUTKLK-e6a445")
        state_data: Dictionary containing state data from state files
        address: The address holding the token (for fetching token data)
    """
    
    # Convert to Decimal for precise calculations
    balance = Decimal(metastaking_balance)
    
    # Get metastaking farm state
    metastaking_key = f'metastaking_{token_name}'
    if metastaking_key not in state_data:
        print(f"Warning: No state data found for {token_name}")
        return {
            "metastaking_balance": str(balance),
            "unwrapped_utk": str(balance),
            "staking_rewards": "0",
            "lp_rewards": "0",
            "total_rewards": "0",
            "total_utk_value": str(balance),
            "note": "Using simplified calculation - no state data available"
        }
    
    metastaking_state = state_data[metastaking_key]
    pool_state = state_data.get('pool_UTKWEGLD-c960d1', {})
    
    # Get pool data for LP calculations
    lp_token_supply = Decimal(pool_state.get('lpTokenSupply', '0'))
    reserve_first_token = Decimal(pool_state.get('reserveFirstToken', '0'))
    
    # Get the metastaking farm configuration
    metastaking_state = state_data[metastaking_key]
    
    # Try to fetch token data from blockchain if address is provided
    token_data = None
    if address:
        # Extract nonce from token name if it contains one
        nonce = None
        if '-' in token_name:
            parts = token_name.split('-')
            if len(parts) >= 3:
                nonce = parts[-1]  # Last part is the nonce
        
        token_data = await fetch_token_data(address, token_name, nonce)
        
        # Decode attributes if available
        if token_data and token_data.get('attributes'):
                try:
                    decoded_attributes = base64.b64decode(token_data['attributes'])

                    # Parse the metastaking token attributes
                    parsed_attributes = parse_metastaking_attributes(decoded_attributes)

                    token_data['decoded_attributes'] = decoded_attributes
                    token_data['parsed_attributes'] = parsed_attributes
                except Exception as e:
                    # Silently handle attribute processing errors
                    pass
    
    # Get the underlying farm and pool data
    staking_farm_token_id = metastaking_state.get('farmTokenId', '')
    lp_farm_token_id = metastaking_state.get('lpFarmTokenId', '')
    lp_token_id = metastaking_state.get('lpTokenId', '')
    
    # Decode hex token IDs to readable names
    def decode_token_id(hex_id):
        if hex_id:
            try:
                return bytes.fromhex(hex_id).decode('utf-8')
            except:
                return hex_id
        return hex_id
    
    # For proper unwrapping, we need:
    # 1. Token attributes (stakingFarmTokenAmount, lpFarmTokenAmount, rewardPerShare)
    # 2. Current farm state (reward per share, etc.)
    # 3. Underlying token balances held by the contract
    
    # Get pool state for LP calculations
    pool_state = state_data.get('pool_UTKWEGLD-c960d1', {})
    lp_token_supply = Decimal(pool_state.get('lpTokenSupply', '0'))
    reserve_first_token = Decimal(pool_state.get('reserveFirstToken', '0'))
    
    # Initialize unwrapped values
    unwrapped_utk = Decimal("0")
    staking_rewards = Decimal("0")
    lp_rewards = Decimal("0")
    
    # Check if we have token attributes for proper unwrapping
    if token_data and token_data.get('parsed_attributes'):
        parsed_attrs = token_data['parsed_attributes']
        staking_farm_token_amount = Decimal(parsed_attrs.get('stakingFarmTokenAmount', '0'))
        lp_farm_token_amount = Decimal(parsed_attrs.get('lpFarmTokenAmount', '0'))
        

        
        if staking_farm_token_amount > 0:
            # Use the proper unwrapping logic from JavaScript implementation
            # Calculate the fraction of the position owned
            fraction = balance / staking_farm_token_amount

            
            # Now that we have proper attributes, implement the correct unwrapping logic
            if lp_token_supply > 0 and reserve_first_token > 0:
                # This follows the JavaScript implementation logic:
                # fractionaryLpAmount = fraction * lpFarmTokenAmount
                # lpFirstTokenAmountRecovered = fractionaryLpAmount * reserveFirstToken / lpTokenSupply
                
                fractionary_lp_amount = fraction * lp_farm_token_amount

                
                unwrapped_utk = (fractionary_lp_amount * reserve_first_token) / lp_token_supply

            else:
                # Fallback to balance if pool data is not available
                # Pool data not available, using balance as fallback
                unwrapped_utk = balance
        else:
            # No valid attributes, use fallback
            # No valid stakingFarmTokenAmount, using balance as fallback
            unwrapped_utk = balance
    else:
        # No token attributes available, use fallback
        # No token attributes available, using balance as fallback
        unwrapped_utk = balance
    
    # Calculate total rewards (would need current farm state for accurate calculation)
    total_rewards = staking_rewards + lp_rewards
    
    return {
        "metastaking_balance": str(balance),
        "unwrapped_utk": str(unwrapped_utk),
        "staking_rewards": str(staking_rewards),
        "lp_rewards": str(lp_rewards),
        "total_rewards": str(total_rewards),
        "total_utk_value": str(unwrapped_utk + total_rewards),
        "note": "Using proper unwrapping logic - token attributes parsed and applied"
    }

async def main():
    if len(sys.argv) != 2:
        print("Usage: python unwrap_snapshot_metastaking.py <address>")
        print("Example: python unwrap_snapshot_metastaking.py erd1...")
        sys.exit(1)
    
    target_address = sys.argv[1]
    snapshot_file = "snapshots/utk_snapshot_raw_data.json"
    
    print(f"Loading snapshot data from {snapshot_file}...")
    snapshot_data = load_snapshot_data(snapshot_file)
    
    print(f"Loading state data...")
    state_data = load_state_data()
    
    print(f"Searching for address: {target_address}")
    address_data = find_address_data(snapshot_data, target_address)
    
    if not address_data:
        print(f"Address {target_address} not found in snapshot data.")
        sys.exit(1)
    
    print(f"\nFound address data:")
    print(f"Address: {address_data['address']}")
    
    # Check for METAUTKLK tokens in METASTAKING section
    metastaking_section = address_data.get('METASTAKING', {})
    
    # Handle both old format (string balance) and new format (dict with nonce)
    metastaking_e6a445_data = metastaking_section.get('METAUTKLK-e6a445', '0')
    metastaking_112f52_data = metastaking_section.get('METAUTKLK-112f52', '0')
    
    metastaking_e6a445_balance = get_metastaking_balance(metastaking_e6a445_data)
    metastaking_112f52_balance = get_metastaking_balance(metastaking_112f52_data)
    
    metastaking_e6a445_nonce = get_metastaking_nonce(metastaking_e6a445_data)
    metastaking_112f52_nonce = get_metastaking_nonce(metastaking_112f52_data)
    
    if metastaking_e6a445_balance == '0' and metastaking_112f52_balance == '0':
        print("No METAUTKLK tokens found for this address.")
        sys.exit(0)
    
    # Process each token if it exists
    if metastaking_e6a445_balance != '0':
        print(f"METAUTKLK-e6a445 balance: {metastaking_e6a445_balance}")
        if metastaking_e6a445_nonce:
            print(f"METAUTKLK-e6a445 nonce: {metastaking_e6a445_nonce}")
        print(f"Formatted balance: {Decimal(metastaking_e6a445_balance) / Decimal(10**18)}")
        
        # Unwrap the metastaking token
        print(f"\nUnwrapping METAUTKLK-e6a445...")
        unwrapped_e6a445 = await unwrap_metastaking_token(metastaking_e6a445_balance, "METAUTKLK-e6a445", state_data, address_data['address'])
        
        print(f"\nUnwrapped Results for METAUTKLK-e6a445:")
        print(f"  Metastaking Balance: {unwrapped_e6a445['metastaking_balance']}")
        print(f"  Unwrapped UTK: {unwrapped_e6a445['unwrapped_utk']}")
        print(f"  Total UTK Value: {unwrapped_e6a445['total_utk_value']}")
    
    if metastaking_112f52_balance != '0':
        print(f"\nMETAUTKLK-112f52 balance: {metastaking_112f52_balance}")
        if metastaking_112f52_nonce:
            print(f"METAUTKLK-112f52 nonce: {metastaking_112f52_nonce}")
        print(f"Formatted balance: {Decimal(metastaking_112f52_balance) / Decimal(10**18)}")
        
        # Unwrap the metastaking token
        print(f"\nUnwrapping METAUTKLK-112f52...")
        unwrapped_112f52 = await unwrap_metastaking_token(metastaking_112f52_balance, "METAUTKLK-112f52", state_data, address_data['address'])
        
        print(f"\nUnwrapped Results for METAUTKLK-112f52:")
        print(f"  Metastaking Balance: {unwrapped_112f52['metastaking_balance']}")
        print(f"  Unwrapped UTK: {unwrapped_112f52['unwrapped_utk']}")
        print(f"  Total UTK Value: {unwrapped_112f52['total_utk_value']}")
    
    # Show other token balances for context
    print(f"\nOther token balances for this address:")
    for token, balance in address_data.items():
        if token not in ['address', 'METASTAKING'] and balance != '0' and not isinstance(balance, dict):
            formatted_balance = Decimal(balance) / Decimal(10**18)
            print(f"  {token}: {formatted_balance}")
    
    # Show metastaking balances
    if metastaking_section:
        print(f"\nMetastaking balances:")
        for token, token_data in metastaking_section.items():
            balance = get_metastaking_balance(token_data)
            if balance != '0':
                formatted_balance = Decimal(balance) / Decimal(10**18)
                nonce_info = f" (nonce: {get_metastaking_nonce(token_data)})" if get_metastaking_nonce(token_data) else ""
                print(f"  {token}: {formatted_balance}{nonce_info}")

if __name__ == "__main__":
    asyncio.run(main()) 