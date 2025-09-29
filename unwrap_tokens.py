#!/usr/bin/env python3
"""
Comprehensive Token Unwrapping Module
Converts various token types to their UTK equivalent:
- LP tokens (liquidity pool tokens)
- Farm tokens (staked LP tokens)
- Staking tokens (SUTK - staked UTK)
"""

import asyncio
from decimal import Decimal
from typing import Dict, Any

from state_fetch import get_pool_data, get_farm_data, state_fetcher

# XExchange LP token configurations
XEXCHANGE_TOKENS = {
    'UTKWEGLD-c960d1': {
        'first_token': 'UTK-2f80e9',
        'second_token': 'WEGLD-bd4d79',
        'pool_address': 'erd1qqqqqqqqqqqqqpgq0lzzvt2faev4upyf586tg38s84d7zsaj2jpsglugga'
    },
    'UTKUSH-587b46': {
        'first_token': 'UTK-2f80e9',
        'second_token': 'USH-111e09',
        'pool_address': 'erd1qqqqqqqqqqqqqpgqlt8sksgnhk98pm2chnjwhz5cat7s5wy72jpsgdrmac'
    },
    'UTKWEGLDF-5b9d50': {
        'first_token': 'UTK-2f80e9',
        'second_token': 'WEGLD-bd4d79',
        'pool_address': None  # Will be determined dynamically
    },
    'UTKWEGLDFL-ba26d2': {
        'first_token': 'UTK-2f80e9',
        'second_token': 'WEGLD-bd4d79',
        'pool_address': None  # Will be determined dynamically
    }
}

# Farm token configurations (excluding SUTK)
FARM_TOKENS = {
    'UTKWEGLDF-5b9d50': {
        'address': 'erd1qqqqqqqqqqqqqpgqmaj6qc4c6f9ldkuwllqh7pyd8e9yu3m82jpscc6f9s',
        'state_filename': 'state_farm_UTKWEGLDF-5b9d50.json'
    },
    'UTKWEGLDFL-082aec': {
        'address': 'erd1qqqqqqqqqqqqqpgq3f8jfeg34ujzy0muhe9dvn5yngwgud022jpsscjxgl',
        'state_filename': 'state_farm_UTKWEGLDFL-082aec.json'
    },
    'UTKWEGLDFL-ba26d2': {
        'address': 'erd1qqqqqqqqqqqqqpgq4acurmluezvmhna8tztgcrnwh0l70a2wkp2sfh6jkp',
        'state_filename': 'state_farm_UTKWEGLDFL-ba26d2.json'
    }
}

async def unwrapLPToken(token_identifier: str, lp_balance: str) -> Decimal:
    """
    Unwrap LP (Liquidity Pool) tokens to their UTK equivalent
    LP tokens represent a share of a liquidity pool
    """
    if token_identifier not in XEXCHANGE_TOKENS:
        print(f"Unknown LP token: {token_identifier}")
        return Decimal('0')
    
    # Get pool data using centralized state fetching
    pool_data = await get_pool_data(token_identifier)
    if not pool_data:
        print(f"No pool data found for {token_identifier}")
        return Decimal('0')
    
    # Parse values
    lp_balance_decimal = Decimal(lp_balance)
    lp_token_supply = Decimal(pool_data['lpTokenSupply'])
    reserve_utk = Decimal(pool_data['reserveFirstToken'])
    
    # Calculate UTK equivalent using the same formula as JS code
    # UTK = (LP_BALANCE / LP_TOTAL_SUPPLY) * UTK_RESERVE
    utk_equivalent = (lp_balance_decimal / lp_token_supply) * reserve_utk
    
    print(f"LP Token: {token_identifier}")
    print(f"  LP Balance: {lp_balance}")
    print(f"  LP Token Supply: {lp_token_supply}")
    print(f"  UTK Reserve: {reserve_utk}")
    print(f"  UTK Equivalent: {utk_equivalent}")
    
    return utk_equivalent

async def unwrapFarmToken(token_identifier: str, farm_balance: str, farm_state: Dict[str, Any], lp_state: Dict[str, Any]) -> Decimal:
    """
    Unwrap farm tokens to their UTK equivalent
    Farm tokens represent LP tokens that are staked in a farm
    """
    if not farm_state or not lp_state:
        print(f"Missing state data for farm token {token_identifier}")
        return Decimal('0')
    
    try:
        # Parse values
        farm_balance_decimal = Decimal(farm_balance)
        farm_token_supply = Decimal(farm_state['farmTokenSupply'])
        farming_token_reserve = Decimal(farm_state['farmingTokenReserve'])
        lp_token_supply = Decimal(lp_state['lpTokenSupply'])
        reserve_utk = Decimal(lp_state['reserveFirstToken'])
        
        # Step 1: Convert farm tokens to LP tokens
        # LP tokens = (farm_balance / farm_token_supply) * farming_token_reserve
        lp_tokens = (farm_balance_decimal / farm_token_supply) * farming_token_reserve
        
        # Step 2: Convert LP tokens to UTK
        # UTK = (lp_tokens / lp_token_supply) * reserve_utk
        utk_equivalent = (lp_tokens / lp_token_supply) * reserve_utk
        
        print(f"Farm Token: {token_identifier}")
        print(f"  Farm Balance: {farm_balance}")
        print(f"  Farm Token Supply: {farm_token_supply}")
        print(f"  Farming Token Reserve: {farming_token_reserve}")
        print(f"  LP Tokens: {lp_tokens}")
        print(f"  LP Token Supply: {lp_token_supply}")
        print(f"  UTK Reserve: {reserve_utk}")
        print(f"  UTK Equivalent: {utk_equivalent}")
        
        return utk_equivalent
        
    except Exception as e:
        print(f"Error calculating UTK from farm token {token_identifier}: {e}")
        return Decimal('0')

async def unwrapStakingToken(token_identifier: str, staking_balance: str) -> Decimal:
    """
    Unwrap staking tokens (SUTK) to their UTK equivalent
    SUTK tokens represent staked UTK tokens
    """
    if token_identifier != 'SUTK-ba35f3':
        print(f"Unknown staking token: {token_identifier}")
        return Decimal('0')
    
    # SUTK tokens are 1:1 with UTK (they represent staked UTK)
    # No unwrapping calculation needed, just return the balance
    staking_balance_decimal = Decimal(staking_balance)
    
    print(f"Staking Token: {token_identifier}")
    print(f"  Staking Balance: {staking_balance}")
    print(f"  UTK Equivalent: {staking_balance_decimal} (1:1 ratio)")
    
    return staking_balance_decimal

async def unwrap_xexchange_tokens(xexchange_balances: Dict[str, str]) -> Decimal:
    """
    Unwrap XExchange tokens to their UTK equivalent
    Handles both LP tokens and farm tokens
    """
    print("\n=== Unwrapping XExchange Tokens ===")
    print(f"Input balances: {xexchange_balances}")
    
    total_utk_equivalent = Decimal('0')
    
    for token_identifier, balance in xexchange_balances.items():
        if balance == '0' or not balance:
            continue
            
        print(f"\nProcessing {token_identifier}...")
        
        if token_identifier in ['UTKWEGLD-c960d1', 'UTKUSH-587b46']:
            # These are LP tokens - unwrap directly
            utk_equivalent = await unwrapLPToken(token_identifier, balance)
        elif token_identifier in ['UTKWEGLDF-5b9d50', 'UTKWEGLDFL-ba26d2']:
            # These are farm tokens - need to unwrap through farm logic
            if token_identifier in FARM_TOKENS:
                # Get farm state
                farm_state = await get_farm_data(token_identifier)
                if not farm_state:
                    continue
                    
                # Get LP pool state (assuming all farms use UTKWEGLD pool)
                lp_token = 'UTKWEGLD-c960d1'
                lp_state = await get_pool_data(lp_token)
                if not lp_state:
                    continue
                    
                # Unwrap farm token
                utk_equivalent = await unwrapFarmToken(token_identifier, balance, farm_state, lp_state)
            else:
                print(f"Unknown farm token: {token_identifier}")
                utk_equivalent = Decimal('0')
        else:
            print(f"Unknown XExchange token: {token_identifier}")
            utk_equivalent = Decimal('0')
            
        total_utk_equivalent += utk_equivalent
    
    print(f"\nTotal UTK equivalent: {total_utk_equivalent}")
    return total_utk_equivalent

async def unwrap_farm_tokens(farm_balances: Dict[str, str]) -> Decimal:
    """
    Unwrap farm tokens to their UTK equivalent and generate state JSON files
    """
    print("\n=== Unwrapping Farm Tokens ===")
    print(f"Input balances: {farm_balances}")
    
    total_utk_equivalent = Decimal('0')
    
    for farm_token, balance in farm_balances.items():
        if balance == '0' or not balance or farm_token not in FARM_TOKENS:
            continue
            
        print(f"\nProcessing {farm_token}...")
        
        # Get farm state using centralized state fetching
        farm_state = await get_farm_data(farm_token)
        if not farm_state:
            continue
            
        # Save farm state to JSON
        state_filename = FARM_TOKENS[farm_token]['state_filename']
        await state_fetcher.save_state_to_json(farm_state, state_filename)
        
        # Get LP pool state (assuming all farms use UTKWEGLD pool)
        lp_token = 'UTKWEGLD-c960d1'
        lp_state = await get_pool_data(lp_token)
        if not lp_state:
            continue
            
        # Save LP state to JSON (only once)
        if farm_token == list(FARM_TOKENS.keys())[0]:  # Only save once
            lp_state_filename = 'state_pool_UTKWEGLD-c960d1.json'
            await state_fetcher.save_state_to_json(lp_state, lp_state_filename)
        
        # Calculate UTK equivalent using the unwrapFarmToken function
        utk_equivalent = await unwrapFarmToken(farm_token, balance, farm_state, lp_state)
        total_utk_equivalent += utk_equivalent
    
    print(f"\nTotal UTK equivalent: {total_utk_equivalent}")
    return total_utk_equivalent

async def test_unwrap():
    """Test function for unwrapping all token types"""
    print("=== Testing Comprehensive Token Unwrapping ===")
    
    # Test LP tokens
    print("\n--- Testing LP Token Unwrapping ---")
    lp_test_balances = {
        'UTKWEGLD-c960d1': '13857100000000000000'  # 13.8571 LP tokens
    }
    lp_result = await unwrap_xexchange_tokens(lp_test_balances)
    
    # Test farm tokens
    print("\n--- Testing Farm Token Unwrapping ---")
    farm_test_balances = {
        'UTKWEGLDF-5b9d50': '1000000000000000000',  # 1 farm token
        'UTKWEGLDFL-082aec': '500000000000000000',  # 0.5 farm token
        'UTKWEGLDFL-ba26d2': '2000000000000000000'  # 2 farm tokens
    }
    farm_result = await unwrap_farm_tokens(farm_test_balances)
    
    # Test staking tokens
    print("\n--- Testing Staking Token Unwrapping ---")
    staking_test_balances = {
        'SUTK-ba35f3': '1000000000000000000'  # 1 SUTK token
    }
    staking_result = await unwrapStakingToken('SUTK-ba35f3', staking_test_balances['SUTK-ba35f3'])
    
    # Total results
    total_result = lp_result + farm_result + staking_result
    print(f"\n=== Final Results ===")
    print(f"LP tokens: {lp_result}")
    print(f"Farm tokens: {farm_result}")
    print(f"Staking tokens: {staking_result}")
    print(f"Total UTK equivalent: {total_result}")
    
    return total_result

if __name__ == "__main__":
    asyncio.run(test_unwrap()) 