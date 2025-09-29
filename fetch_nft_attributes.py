#!/usr/bin/env python3

import asyncio
import json
import codecs
from multiversx_sdk import Address, ProxyNetworkProvider

async def fetch_nft_attributes():
    # Address that holds METAUTKLK-e6a445 tokens
    address = "erd1cpztxp2zmaugthuqcayduew2x43z03jxpxfvpnlvpsc42e806mmqcdurzy"
    
    # Create network provider
    provider = ProxyNetworkProvider("https://gateway.multiversx.com")
    
    try:
        # Get NFTs for the address
        address_obj = Address(address)
        nfts = await provider.get_non_fungible_tokens_of_account(address_obj)
        
        print(f"Found {len(nfts)} NFTs for address {address}")
        
        # Look for METAUTKLK-e6a445 tokens
        for nft in nfts:
            if 'METAUTKLK-e6a445' in nft.identifier:
                print(f"\nFound METAUTKLK-e6a445 NFT:")
                print(f"Identifier: {nft.identifier}")
                print(f"Nonce: {nft.nonce}")
                print(f"Balance: {nft.balance}")
                print(f"Attributes: {nft.attributes}")
                
                # Try to decode attributes if they exist
                if nft.attributes:
                    print(f"Attributes (hex): {nft.attributes}")
                    try:
                        # Decode hex attributes
                        decoded_attrs = codecs.decode(nft.attributes, 'hex')
                        print(f"Attributes (decoded): {decoded_attrs}")
                    except Exception as e:
                        print(f"Could not decode attributes: {e}")
                
                return nft
        
        print("No METAUTKLK-e6a445 NFTs found")
        
    except Exception as e:
        print(f"Error fetching NFTs: {e}")

if __name__ == "__main__":
    asyncio.run(fetch_nft_attributes()) 