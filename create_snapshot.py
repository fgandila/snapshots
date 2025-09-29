#!/usr/bin/env python3

import json
import datetime
from pathlib import Path

def create_snapshot():
    """
    Create a simplified snapshot from voting power data
    """
    
    # Check if voting power file exists
    voting_power_file = Path('utk_voting_power.json')
    if not voting_power_file.exists():
        print("Error: utk_voting_power.json not found!")
        print("Please run snapshot_processor.py first to generate the voting power data.")
        return
    
    try:
        # Load voting power data
        print("Loading voting power data...")
        with open(voting_power_file, 'r') as f:
            voting_data = json.load(f)
        
        # Check if voting_data is a list (array of holders) or dict with holders property
        if isinstance(voting_data, list):
            holders_data = voting_data
            total_voting_power = sum(int(holder['total_voting_power']) for holder in holders_data)
        else:
            holders_data = voting_data.get('holders', [])
            total_voting_power = voting_data.get('total_voting_power', '0')
        
        if not holders_data:
            print("No holders data found in utk_voting_power.json")
            return
        
        # Create simplified snapshot data
        snapshot_holders = []
        for holder in holders_data:
            simplified_holder = {
                'address': holder['address'],
                'balance': holder['total_voting_power']
            }
            snapshot_holders.append(simplified_holder)
        
        # Create snapshot metadata
        snapshot_data = {
            'timestamp': datetime.datetime.now().isoformat(),
            'total_holders': len(snapshot_holders),
            'total_voting_power': str(total_voting_power),
            'source_file': 'utk_voting_power.json',
            'holders': snapshot_holders
        }
        
        # Save simplified snapshot
        output_file = 'utk_snapshot.json'
        with open(output_file, 'w') as f:
            json.dump(snapshot_data, f, indent=2)
        
        print(f"✅ Created {output_file}")
        print(f"📊 Total holders: {len(snapshot_holders)}")
        print(f"🗳️  Total voting power: {total_voting_power}")
        
        # Show first few entries as sample
        if snapshot_holders:
            print("\n📋 Sample entries:")
            for i, holder in enumerate(snapshot_holders[:3]):
                print(f"   {i+1}. {holder['address']}: {holder['balance']}")
            if len(snapshot_holders) > 3:
                print(f"   ... and {len(snapshot_holders) - 3} more")
        
    except Exception as e:
        print(f"Error processing voting power data: {e}")

if __name__ == "__main__":
    create_snapshot() 