import pandas as pd
import json
from pathlib import Path
from src.url_fetch import list_municipalities

# Get backend directory
backend_dir = Path(__file__).parent
backend_data_dir = backend_dir.parent / "backend" / "data"

# Read municipality codes from ListedURLS.txt
municipality_codes = list_municipalities()
print(f"Found {len(municipality_codes)} municipalities in ListedURLS.txt")

# Manual mapping: ListedURLS code -> Proper Swedish municipality name (with ÅÄÖ)
MUNICIPALITY_NAME_MAP = {
    'goteborg': 'Göteborg',
    'falun': 'Falun',
    'boden': 'Boden',
    'pitea': 'Piteå',
    'orust': 'Orust',
    'lycksele': 'Lycksele',
    'vannas': 'Vännäs',
    'robertsfors': 'Robertsfors',
    'solleftea': 'Sollefteå',
    'ornskoldsvik': 'Örnsköldsvik',
    'are': 'Åre',
    'ostersund': 'Östersund',
    'ange': 'Ånge',
    'sundsvall': 'Sundsvall',
    'harjedalen': 'Härjedalen',
    'ljusdal': 'Ljusdal',
    'hudiksvall': 'Hudiksvall',
    'nordanstig': 'Nordanstig',
    'ovanaker': 'Ovanåker',
    'bollnas': 'Bollnäs',
    'soderhamn': 'Söderhamn',
    'gavle': 'Gävle',
    'tierp': 'Tierp',
    'sala': 'Sala',
    'koping': 'Köping',
    'habo': 'Habo',
    'kungsor': 'Kungsör',
    'kristinehamn': 'Kristinehamn',
    'karlskoga': 'Karlskoga',
    'gullspang': 'Gullspång',
    'flen': 'Flen',
    'vingaker': 'Vingåker',
    'finspang': 'Finspång',
    'motala': 'Motala',
    'norrkoping': 'Norrköping',
    'lysekil': 'Lysekil',
    'lillaedet': 'Lilla Edet',
    'lerum': 'Lerum',
    'atvidaberg': 'Åtvidaberg',
    'vastervik': 'Västervik',
    'mark': 'Mark',
    'oskarshamn': 'Oskarshamn',
    'gotland': 'Gotland',
    'hogsby': 'Högsby',
    'nybro': 'Nybro',
    'karlshamn': 'Karlshamn',
    'solvesborg': 'Sölvesborg',
    'bromolla': 'Bromölla',
    'horby': 'Hörby',
    'kavlinge': 'Kävlinge',
    'sorsele': 'Sorsele'
}

# Read municipality_population2018.dta first to get numeric codes
pop_path = backend_data_dir / "spmapid.dta"
pop_df = pd.read_stata(str(pop_path))
print(f"\nLoaded spmapid.dta with {len(pop_df)} rows")

# Identify columns in population file
pop_code_col = None
pop_name_col = None

for col in pop_df.columns:
    col_lower = col.lower()
    if 'code' in col_lower and not pop_code_col:
        pop_code_col = col
    if ('namn' in col_lower or 'name' in col_lower) and not pop_name_col:
        pop_name_col = col

print(f"  Code column: {pop_code_col}")
print(f"  Name column: {pop_name_col}")

# Create a lookup dictionary: normalized name -> numeric code
def normalize_for_matching(text):
    """Normalize text for matching (lowercase, remove special chars)"""
    if pd.isna(text):
        return ''
    text = str(text).lower()
    text = text.replace('å', 'a').replace('ä', 'a').replace('ö', 'o')
    text = text.replace(' ', '').replace('-', '')
    return text

name_to_numeric_code = {}
if pop_name_col and pop_code_col:
    for _, row in pop_df.iterrows():
        if pd.notna(row[pop_name_col]) and pd.notna(row[pop_code_col]):
            name = str(row[pop_name_col])
            numeric_code = int(row[pop_code_col])
            normalized = normalize_for_matching(name)
            name_to_numeric_code[normalized] = {
                'name': name,
                'numeric_code': numeric_code
            }

# Create the mapping from codes to names (with name, code, and numeric_code)
municipality_name_map = {}
for code in municipality_codes:
    proper_name = None
    if code in MUNICIPALITY_NAME_MAP:
        proper_name = MUNICIPALITY_NAME_MAP[code]
    else:
        print(f"Warning: {code} not found in manual mapping, using capitalized version")
        proper_name = code.capitalize()
    
    # Try to find numeric code by matching the proper name
    numeric_code = None
    proper_name_normalized = normalize_for_matching(proper_name)
    
    if proper_name_normalized in name_to_numeric_code:
        numeric_code = name_to_numeric_code[proper_name_normalized]['numeric_code']
    else:
        # Try fuzzy matching
        for normalized, data in name_to_numeric_code.items():
            if proper_name_normalized == normalized or \
               proper_name_normalized in normalized or \
               normalized in proper_name_normalized:
                numeric_code = data['numeric_code']
                break
    
    municipality_name_map[code] = {
        'proper_name': proper_name,
        'safe_name': code,
        'municipality_code': numeric_code,
    }
    
    if numeric_code is None:
        print(f"Warning: Could not find numeric code for {code} ({proper_name})")

# Canonical Göteborg id — keep in lockstep with etl.municipalities.GBG_MUNICIPALITY_SAFE_NAME (#41)
GBG_MUNICIPALITY_SAFE_NAME = 'goteborg-1480'

# Add Göteborg even though it's not in ListedURLS.txt (it uses API instead)
# This ensures it's included in the map with proper name mapping
if GBG_MUNICIPALITY_SAFE_NAME not in municipality_name_map:
    goteborg_proper_name = MUNICIPALITY_NAME_MAP.get('goteborg', 'Göteborg')
    goteborg_normalized = normalize_for_matching(goteborg_proper_name)
    
    goteborg_numeric_code = None
    if goteborg_normalized in name_to_numeric_code:
        goteborg_numeric_code = name_to_numeric_code[goteborg_normalized]['numeric_code']
    else:
        # Try fuzzy matching
        for normalized, data in name_to_numeric_code.items():
            if goteborg_normalized == normalized or \
               goteborg_normalized in normalized or \
               normalized in goteborg_normalized:
                goteborg_numeric_code = data['numeric_code']
                break
    
    municipality_name_map[GBG_MUNICIPALITY_SAFE_NAME] = {
        'proper_name': goteborg_proper_name,
        'safe_name': GBG_MUNICIPALITY_SAFE_NAME,
        'municipality_code': goteborg_numeric_code,
    }
    
    if goteborg_numeric_code is None:
        print(f"Warning: Could not find numeric code for {GBG_MUNICIPALITY_SAFE_NAME} ({goteborg_proper_name})")
    else:
        print(f"✓ Added Göteborg to municipality mapping (code: {goteborg_numeric_code})")

# Create the JSON mapping file
output_dir = backend_data_dir
mapping_file = output_dir / "municipality_names.json"
with open(mapping_file, 'w', encoding='utf-8') as f:
    json.dump(municipality_name_map, f, ensure_ascii=False, indent=2)

print(f"\n✓ Created {mapping_file}")
print(f"  Mapped {len(municipality_name_map)} municipalities")
print(f"\nSample mappings:")
for code, data in list(municipality_name_map.items())[:10]:
    print(f"  {code} -> {data['proper_name']} (safe_name: {data['safe_name']}, numeric: {data['municipality_code']})")

# Create municipality_in_system data file
print(f"\nCreating municipality_in_system data file...")

if pop_code_col and pop_name_col and len(pop_df) > 0:
    # Get the set of proper municipality names that are in our system
    municipalities_in_system_names = {data['proper_name'] for data in municipality_name_map.values()}
    
    # Create in_system data based on population file structure
    in_system_data = []
    
    for _, row in pop_df.iterrows():
        mun_code = row[pop_code_col]
        mun_name = str(row[pop_name_col]) if pd.notna(row[pop_name_col]) else ''
        
        # Check if this municipality is in our system by comparing names
        mun_name_normalized = normalize_for_matching(mun_name)
        in_system = False
        
        # Check if any of our mapped names match this municipality name
        for mapped_name in municipalities_in_system_names:
            mapped_normalized = normalize_for_matching(mapped_name)
            if mun_name_normalized == mapped_normalized:
                in_system = True
                break
        
        in_system_data.append({
            pop_code_col: int(mun_code) if pd.notna(mun_code) else None,
            pop_name_col: mun_name,
            'in_system': in_system
        })
    
    in_system_df = pd.DataFrame(in_system_data)
    
    # Save as JSON
    in_system_json = output_dir / "municipality_in_system.json"
    in_system_df.to_json(in_system_json, orient='records', force_ascii=False, indent=2)
    print(f"✓ Created {in_system_json}")
    print(f"  Contains {len(in_system_df)} municipalities")
    in_system_count = len(in_system_df[in_system_df['in_system'] == True])
    print(f"  {in_system_count} municipalities in system ({in_system_count/len(in_system_df)*100:.1f}%)")
    
    # Also save as .dta file similar to municipality_population2018.dta
    in_system_dta = output_dir / "municipality_in_system.dta"
    in_system_df.to_stata(str(in_system_dta), write_index=False)
    print(f"✓ Created {in_system_dta}")
else:
    print("Could not create in_system file - missing required columns or population data")
    if not pop_code_col:
        print("  Missing: code column")
    if not pop_name_col:
        print("  Missing: name column")

print("\nDone!")
