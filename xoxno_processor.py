#!/usr/bin/env python3

import asyncio
import aiohttp
import json
import base64
import argparse
from decimal import Decimal
from datetime import datetime
from typing import List, Optional, Dict
from multiversx_sdk import Address, ProxyNetworkProvider, MainnetEntrypoint, TransactionsFactoryConfig
from config import UTK_TOKEN, GATEWAY_BASE_URL

# XOXNO Lend Controller contract
LEND_CONTROLLER_ADDRESS = "erd1qqqqqqqqqqqqqpgqyq9mwxkq7zelkupafta5ah95pw6362j745qsk5mdzw"

# Configuration
MAX_CONCURRENT_REQUESTS = 5
REQUEST_DELAY = 0.1

class XLendSupplyTracker:
    def __init__(self):
        self.supply_data = []
        self.semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
        # Initialize MultiversX SDK
        self.entrypoint = MainnetEntrypoint()
        self.api = self.entrypoint.create_network_provider()
        # UTK has 18 decimals
        self.UTK_DECIMALS = 18
        
    async def verify_contract_address(self, session: aiohttp.ClientSession) -> bool:
        """Verify if the contract address exists and get basic info"""
        url = f"{GATEWAY_BASE_URL}/address/{LEND_CONTROLLER_ADDRESS}"
        
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as response:
                if response.status == 200:
                    data = await response.json()
                    print(f"Contract found: {data.get('data', {}).get('address', 'Unknown')}")
                    print(f"   Type: {data.get('data', {}).get('type', 'Unknown')}")
                    print(f"   Balance: {data.get('data', {}).get('balance', 'Unknown')}")
                    return True
                else:
                    print(f"Contract not found: {response.status}")
                    return False
        except Exception as e:
            print(f"Error verifying contract: {e}")
            return False

    async def get_transactions_from_api(self, session: aiohttp.ClientSession) -> List[Dict]:
        """Get transactions using MultiversX SDK"""
        try:
            # Get transactions for the contract address
            address = Address.from_bech32(LEND_CONTROLLER_ADDRESS)
            transactions = await self.api.get_address_transactions(address)
            
            print(f"Found {len(transactions)} transactions")
            return transactions
        except Exception as e:
            print(f"Error fetching transactions with SDK: {e}")
            return []

    async def analyze_transaction(self, tx_data: Dict) -> Optional[Dict]:
        """Analyze a single transaction for UTK supply information"""
        try:
            sender = tx_data.get('sender', '')
            receiver = tx_data.get('receiver', '')
            tx_hash = tx_data.get('txHash', '')
            
            # Skip detailed transaction logging in production
            
            # Check for ESDT transfers in the transaction
            esdt_transfers = tx_data.get('esdtValues', [])
            utk_amount = '0'
            nft_identifier = None
            
            # Look specifically for UTK-2f80e9 transfers
            for transfer in esdt_transfers:
                if transfer.get('identifier') == UTK_TOKEN:
                    utk_amount = transfer.get('value', '0')
                    break

            # If no ESDT transfer found, check if this is a MultiESDTNFTTransfer
            if utk_amount == '0':
                data_field = tx_data.get('data', '')
                if data_field:
                    try:
                        decoded_data = base64.b64decode(data_field).decode('utf-8')
                        # Parse the decoded data for MultiESDTNFTTransfer
                        if 'MultiESDTNFTTransfer' in decoded_data:
                            parts = decoded_data.split('@')
                            for i, part in enumerate(parts):
                                if part == bytes.fromhex('5554' + UTK_TOKEN.replace('UTK-', '')).decode('utf-8', errors='ignore'):
                                    # Found UTK token, next part should be amount
                                    if i + 1 < len(parts):
                                        try:
                                            utk_amount = str(int(parts[i + 1], 16))
                                        except ValueError:
                                            pass
                                    break
                    except Exception as e:
                        print(f"Error parsing data field for tx {tx_hash}: {e}")

            # Only process transactions with UTK transfers
            if utk_amount != '0':
                utk_decimal = Decimal(utk_amount) / (10 ** self.UTK_DECIMALS)
                
                return {
                    'tx_hash': tx_hash,
                    'sender': sender,
                    'address': sender,  # The address that supplied UTK
                    'UTK_SUPPLIED': utk_decimal,
                    'timestamp': tx_data.get('timestamp', 0),
                    'NFT': None  # Will be populated later when fetching NFTs
                }
            
            return None
            
        except Exception as e:
            print(f"Error parsing transaction: {e}")
            return None

    async def process_supply_transactions(self):
        """Process all supply transactions"""
        print("Fetching supply transactions from XOXNO Lend Controller...")
        
        async with aiohttp.ClientSession() as session:
            # Verify contract exists
            if not await self.verify_contract_address(session):
                print("Contract address not found or invalid")
                return
            
            # Get transactions
            transactions = await self.get_transactions_from_api(session)
            
            if not transactions:
                print("No transactions found")
                return
            
            print(f"Processing {len(transactions)} transactions...")
            
            # Process each transaction
            for tx_data in transactions:
                supply_info = await self.analyze_transaction(tx_data)
                if supply_info:
                    self.supply_data.append(supply_info)
            
            print(f"Found {len(self.supply_data)} UTK supply transactions")

    async def fetch_xlend_nfts_for_address(self, address: str, session: aiohttp.ClientSession) -> Optional[str]:
        """Fetch XLEND NFTs for a specific address"""
        async with self.semaphore:
            try:
                # Use MultiversX API to get NFTs
                url = f"{GATEWAY_BASE_URL}/address/{address}/nfts?collections=XLEND-dd5c29"
                
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as response:
                    if response.status == 200:
                        data = await response.json()
                        nfts = data.get('data', [])
                        
                        if nfts:
                            # Return the first NFT identifier found
                            return nfts[0].get('identifier')
                        
                    return None
                    
            except Exception as e:
                print(f"Error fetching NFTs for {address}: {e}")
                return None

    async def fetch_missing_nfts(self):
        """Fetch NFT information for addresses that don't have it"""
        print("Fetching XLEND NFTs for addresses without NFT information...")
        
        # Find addresses without NFT information
        addresses_without_nfts = []
        for item in self.supply_data:
            if item.get('NFT') is None:
                addresses_without_nfts.append(item['address'])
        
        if not addresses_without_nfts:
            print("All addresses already have NFT information")
            return
        
        print(f"Fetching NFTs for {len(addresses_without_nfts)} addresses...")
        
        async with aiohttp.ClientSession() as session:
            # Create tasks for concurrent NFT fetching
            tasks = []
            for address in addresses_without_nfts:
                task = self.fetch_xlend_nfts_for_address(address, session)
                tasks.append((address, task))
            
            # Execute tasks with some delay between them
            for address, task in tasks:
                nft_identifier = await task
                
                # Update the supply data with NFT information
                for item in self.supply_data:
                    if item['address'] == address:
                        item['NFT'] = nft_identifier
                        break
                
                # Small delay to avoid overwhelming the API
                await asyncio.sleep(REQUEST_DELAY)
        
        # Count how many addresses still hold NFTs
        addresses_with_nfts = sum(1 for item in self.supply_data if item.get('NFT') is not None)
        print(f"Found NFTs for {addresses_with_nfts}/{len(self.supply_data)} addresses")

    async def fetch_nft_metadata(self, nft_identifier: str, session: aiohttp.ClientSession) -> Optional[Dict]:
        """Fetch metadata for a specific NFT"""
        async with self.semaphore:
            try:
                url = f"{GATEWAY_BASE_URL}/nfts/{nft_identifier}"
                
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data.get('data', {})
                    return None
                    
            except Exception as e:
                print(f"Error fetching NFT metadata for {nft_identifier}: {e}")
                return None

    async def analyze_nft_utk_data(self):
        """Analyze NFT metadata to extract UTK supply information"""
        print("Analyzing NFT metadata for UTK supply information...")
        
        # Load existing supply data
        try:
            with open('xoxno_supply_data.json', 'r') as f:
                existing_data = json.load(f)
                self.supply_data = existing_data.get('supply_data', [])
        except FileNotFoundError:
            print("No existing supply data found. Run without --analyze-nfts first.")
            return
        
        # Filter items that have NFTs
        items_with_nfts = [item for item in self.supply_data if item.get('NFT')]
        
        if not items_with_nfts:
            print("No items with NFT information found")
            return
        
        print(f"Analyzing {len(items_with_nfts)} NFTs...")
        
        async with aiohttp.ClientSession() as session:
            for item in items_with_nfts:
                nft_identifier = item['NFT']
                if nft_identifier:
                    metadata = await self.fetch_nft_metadata(nft_identifier, session)
                    if metadata:
                        # Extract UTK information from metadata
                        # This would depend on the specific structure of XLEND NFT metadata
                        # For now, we'll just store the metadata
                        item['nft_metadata'] = metadata
                    
                    # Small delay between requests
                    await asyncio.sleep(REQUEST_DELAY)
        
        print("Finished analyzing NFT metadata")

    def save_supply_data(self, filename: str = 'xoxno_supply_data.json'):
        """Save supply data to JSON file"""
        # Convert Decimal objects to strings for JSON serialization
        serializable_data = []
        for item in self.supply_data:
            serializable_item = item.copy()
            serializable_item['UTK_SUPPLIED'] = str(item['UTK_SUPPLIED'])
            serializable_data.append(serializable_item)
        
        # Calculate total supplied UTK (excluding addresses that no longer hold NFTs)
        total_supplied_utk = Decimal('0')
        for item in self.supply_data:
            if item.get('NFT'):  # If NFTs were found, they still hold them
                total_supplied_utk += Decimal(str(item['UTK_SUPPLIED']))
        
        data = {
            'timestamp': datetime.now().isoformat(),
            'contract_address': LEND_CONTROLLER_ADDRESS,
            'total_supply_transactions': len(self.supply_data),
            'total_supplied_utk': str(total_supplied_utk),
            'supply_data': serializable_data
        }
        
        with open(filename, 'w') as f:
            json.dump(data, f, indent=2)

        print(f"Supply data saved to {filename}")

    def generate_summary(self):
        """Generate summary statistics"""
        if not self.supply_data:
            print("No supply data to summarize")
            return
        
        total_utk = sum(item['UTK_SUPPLIED'] for item in self.supply_data)
        total_supplied_utk = sum(item['UTK_SUPPLIED'] for item in self.supply_data if item.get('NFT'))
        unique_addresses = len(set(item['address'] for item in self.supply_data))
        active_addresses = len(set(item['address'] for item in self.supply_data if item.get('NFT')))
        
        print("\nSummary:")
        print(f"  total_supply_transactions: {len(self.supply_data)}")
        print(f"  total_supplied_utk: {total_supplied_utk:,.2f}")
        print(f"  unique_addresses: {unique_addresses}")
        print(f"  active_addresses: {active_addresses}")
        print(f"  total_utk_supplied: {total_utk:,.2f}")


def check_and_add_xlend_addresses():
    """Check XLEND addresses and add missing ones to snapshot data"""
    
    # Load XLEND supply data
    with open('xoxno_supply_data.json', 'r') as f:
        xlend_data = json.load(f)
    
    # Get unique addresses from XLEND supply data (only those with NFTs)
    xlend_addresses = {}
    for item in xlend_data['supply_data']:
        if item.get('NFT') is not None:  # Only addresses that still hold NFTs
            xlend_addresses[item['address']] = item['UTK_SUPPLIED']
    
    print(f"XLEND addresses to check: {len(xlend_addresses)}")
    
    # Load snapshot data
    with open('utk_snapshot_raw_data.json', 'r') as f:
        snapshot_data = json.load(f)
    
    print(f"Current snapshot entries: {len(snapshot_data)}")
    
    # Check which addresses exist and which are missing
    existing_addresses = set()
    missing_addresses = {}
    
    # Check which XLEND addresses exist in snapshot
    for entry in snapshot_data:
        addr = entry['address']
        if addr in xlend_addresses:
            existing_addresses.add(addr)
    
    # Find missing XLEND addresses
    for addr, utk_amount in xlend_addresses.items():
        if addr not in existing_addresses:
            missing_addresses[addr] = utk_amount
    
    print(f"Existing in snapshot: {len(existing_addresses)}")
    print(f"Missing from snapshot: {len(missing_addresses)}")
    
    # Add missing addresses to snapshot data
    for address, utk_supplied in missing_addresses.items():
        # Convert UTK amount to proper denomination (18 decimals)
        utk_amount_decimal = Decimal(utk_supplied)
        utk_amount_denominated = utk_amount_decimal * (10 ** 18)
        
        new_entry = {
            "address": address,
            "UTK": "0",
            "SUTK": "0", 
            "HUTK": "0",
            "GUILDS": {},
            "FARMS": {},
            "METASTAKING": {},
            "OTHER": {
                "XOXNO": str(int(utk_amount_denominated))
            }
        }
        snapshot_data.append(new_entry)
    
    # Add OTHER: {} to existing entries that don't have it, and update existing addresses with XOXNO data
    updated_existing = 0
    for entry in snapshot_data:
        if "OTHER" not in entry:
            entry["OTHER"] = {}
        
        # If this address has XLEND supply data, add it to OTHER.XOXNO
        address = entry['address']
        if address in xlend_addresses:
            utk_supplied = xlend_addresses[address]
            utk_amount_decimal = Decimal(utk_supplied)
            utk_amount_denominated = utk_amount_decimal * (10 ** 18)
            entry["OTHER"]["XOXNO"] = str(int(utk_amount_denominated))
            updated_existing += 1
    
    # Save updated snapshot data
    with open('utk_snapshot_raw_data.json', 'w') as f:
        json.dump(snapshot_data, f, indent=2)
    
    print(f"Updated snapshot entries: {len(snapshot_data)}")
    print(f"Successfully processed XLEND addresses: {updated_existing} updated, {len(missing_addresses)} added")
    
    # Show summary of what was added and updated
    if missing_addresses:
        print("\nAdded new addresses with XOXNO supply:")
        for addr, amount in missing_addresses.items():
            print(f"  {addr}: {amount} UTK")
    
    if updated_existing > 0:
        print(f"\nUpdated {updated_existing} existing addresses with XOXNO supply data")
    
    if not missing_addresses and updated_existing == 0:
        print("\nAll XLEND addresses were already present and up to date in snapshot")


async def main():
    parser = argparse.ArgumentParser(description='XOXNO Lend Controller Supply Tracker and Processor')
    
    # Supply tracking options
    parser.add_argument('--fetch-supply', action='store_true',
                       help='Fetch new supply transactions and update xoxno_supply_data.json')
    parser.add_argument('--fetch-nfts', action='store_true',
                       help='Fetch XLEND NFTs for addresses without NFT information')
    parser.add_argument('--analyze-nfts', action='store_true',
                       help='Analyze NFT metadata for UTK supply information')
    parser.add_argument('--output', default='xoxno_supply_data.json',
                       help='Output filename for supply data')
    
    # Processing options
    parser.add_argument('--process-snapshot', action='store_true',
                       help='Process snapshot data and add missing XLEND addresses')
    
    args = parser.parse_args()

    # If processing snapshot, run the sync function
    if args.process_snapshot:
        check_and_add_xlend_addresses()
        return

    # Otherwise, run the supply tracking functionality
    tracker = XLendSupplyTracker()
    
    # Only fetch new supply data if explicitly requested
    if args.fetch_supply:
        await tracker.process_supply_transactions()
        
        # Fetch missing NFTs if requested
        if args.fetch_nfts:
            await tracker.fetch_missing_nfts()
        
        # Save data
        tracker.save_supply_data(args.output)
        
        # Generate summary
        tracker.generate_summary()
    elif args.analyze_nfts:
        # Just analyze NFT metadata
        await tracker.analyze_nft_utk_data()
    else:
        # Default behavior: load and display existing data without fetching new data
        try:
            with open(args.output, 'r') as f:
                existing_data = json.load(f)
            print(f"Using existing supply data from {args.output}")
            print(f"Data timestamp: {existing_data.get('timestamp', 'Unknown')}")
            print(f"Total supply transactions: {existing_data.get('total_supply_transactions', 0)}")
            print(f"Total supplied UTK: {existing_data.get('total_supplied_utk', '0')}")
        except FileNotFoundError:
            print(f"No existing supply data found at {args.output}")
            print("Use --fetch-supply to fetch new supply data")


if __name__ == "__main__":
    asyncio.run(main()) 