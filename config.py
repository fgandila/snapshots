
import os
from pathlib import Path

DEFAULT_PROXY = "https://gateway.multiversx.com"

def get_default_log_file():
    return Path("logs/utk_governance.log")

# Token identifiers for mainnet
UTK_TOKEN = 'UTK-2f80e9'
SUTK_TOKEN = 'SUTK-ba35f3'
HUTK_TOKEN = 'HUTK-4fa4b2'

# Other tokens (1x voting power)
OTHER_TOKENS = [
]

# XExchange tokens list
XEXCHANGE_TOKENS = [
    'UTKWEGLD-c960d1',
    'UTKUSH-587b46',
    'UTKWEGLDF-5b9d50', 
    'UTKWEGLDFL-ba26d2'
]

# Metastaking farm tokens list
METASTAKING_FARM_TOKENS = [
    'METAUTK-291e0e',
    'METAUTKLK-e6a445',
    'METAUTKLK-112f52'
]

# UTKFARM tokens list (Meta-ESDTs)
UTKFARM_TOKENS = [
    'UTKFARM-082ede', 'UTKFARM-113acc', 'UTKFARM-1b0beb', 'UTKFARM-1d2b16', 
    'UTKFARM-1e004c', 'UTKFARM-1fdca9', 'UTKFARM-21e146', 'UTKFARM-228058', 
    'UTKFARM-36308a', 'UTKFARM-3e01e4', 'UTKFARM-3fdc7f', 'UTKFARM-41c742', 
    'UTKFARM-48318a', 'UTKFARM-48a255', 'UTKFARM-49bd29', 'UTKFARM-675056', 
    'UTKFARM-761aad', 'UTKFARM-9994ce', 'UTKFARM-a2d86b', 'UTKFARM-a6c002', 
    'UTKFARM-ac1996', 'UTKFARM-c13985', 'UTKFARM-d24faa', 'UTKFARM-d9ed67', 
    'UTKFARM-e624bc', 'UTKFARM-ea56a3', 'UTKFARM-ec0707', 'UTKFARM-fb9f70'
]

# API endpoints
GATEWAY_BASE_URL = "https://gateway.multiversx.com"
API_BASE_URL = "https://api.multiversx.com" 