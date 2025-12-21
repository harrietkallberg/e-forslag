import os
from dotenv import load_dotenv
from pathlib import Path
import json

# Load environment variables
backend_dir = Path(__file__).parent
env_local_path = backend_dir / ".env.local"
env_path = backend_dir / ".env"

if env_local_path.exists():
    load_dotenv(env_local_path)
elif env_path.exists():
    load_dotenv(env_path)

from src.gbg_fetch import fetch_goteborg

# Fetch data
data = fetch_goteborg(os.environ['GOTEBORG_API_KEY'])

print(f'Total items: {len(data)}')

if data:
    # Extract unique Status labels
    status_labels = set()
    resultat_labels = set()
    beslut_labels = set()
    
    for item in data:
        status = item.get("Status")
        resultat = item.get("Resultat")
        beslut = item.get("Beslut")
        
        if status:
            status_labels.add(status)
        if resultat:
            resultat_labels.add(resultat)
        if beslut:
            beslut_labels.add(beslut)
    
    print('\n' + '='*50)
    print(f'Unique Status labels ({len(status_labels)}):')
    for label in sorted(status_labels):
        print(f'  - {label}')
    print(f'Unique Resultat labels ({len(resultat_labels)}):')
    print('='*50)
    for label in sorted(resultat_labels):
        print(f'  - {label}')
   # print('\n' + '='*50)
   # print(f'Unique Beslut labels ({len(beslut_labels)}):')
   # print('='*50)
   # for label in sorted(beslut_labels):
   #     print(f'  - {label}')
else:
    print('No data returned')

