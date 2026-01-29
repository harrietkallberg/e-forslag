"""
Export map data from spmap coordinate files to JSON format for frontend use.
Based on spmap instructions from https://www.stathelp.se/sv/spmap_sweden_sv.html

This script:
1. Reads spmapid.dta to get the mapping between municipality_code and spmap IDs
2. Reads the coordinate file (swecoord_normal.dta or swecoord_cutouts.dta) to get SVG path data
3. Combines them with municipality_names.json and municipality_in_system.json
4. Exports to JSON for frontend use
"""
import pandas as pd
import json
from pathlib import Path

backend_dir = Path(__file__).parent
# Script is in backend/, so data is in backend/data/
backend_data_dir = backend_dir / "data"
frontend_public_dir = backend_dir.parent / "frontend" / "public"

# Read spmapid.dta - contains ID mappings
spmapid_path = backend_data_dir / "spmapid.dta"
spmapid_df = pd.read_stata(str(spmapid_path))

print(f"Loaded spmapid.dta with {len(spmapid_df)} rows")
print(f"Columns: {spmapid_df.columns.tolist()}")
print(f"\nFirst few rows:")
print(spmapid_df.head())

# Identify columns in spmapid
municipality_code_col = None
spmap_id_col = None  # This will be spmapid_swemap_normal or spmapid_swemap_cutouts

for col in spmapid_df.columns:
    col_lower = col.lower()
    if ('kod' in col_lower or 'code' in col_lower) and 'spmap' not in col_lower:
        municipality_code_col = col
    if 'spmapid' in col_lower:
        spmap_id_col = col  # Use the first spmapid column found

print(f"\nIdentified columns in spmapid:")
print(f"  Municipality code column: {municipality_code_col}")
print(f"  Spmap ID column: {spmap_id_col}")

# Try to find coordinate file (swecoord_normal.dta or swecoord_cutouts.dta)
print(f"\nLooking for coordinate files in: {backend_data_dir}")
print(f"  Directory exists: {backend_data_dir.exists()}")

# List all .dta files in the directory for debugging
if backend_data_dir.exists():
    dta_files = list(backend_data_dir.glob("*.dta"))
    print(f"  Found .dta files: {[f.name for f in dta_files]}")

coordinate_file = None
for coord_name in ['swecoord_normal.dta', 'swecoord_cutouts.dta']:
    coord_path = backend_data_dir / coord_name
    print(f"  Checking: {coord_path}")
    print(f"    Exists: {coord_path.exists()}")
    if coord_path.exists():
        coordinate_file = coord_path
        print(f"\n✓ Found coordinate file: {coord_name}")
        break

if not coordinate_file:
    print("\n⚠ Warning: Coordinate file not found!")
    print(f"  Searched in: {backend_data_dir}")
    print("  Expected one of: swecoord_normal.dta or swecoord_cutouts.dta")
    print("  You can download them from: https://www.stathelp.se/sv/spmap_sweden_sv.html")
    print("\n  For now, creating map data without path information...")
    coordinate_df = None
else:
    # Read coordinate file - contains the actual path/geometry data
    coordinate_df = pd.read_stata(str(coordinate_file))
    print(f"Loaded coordinate file with {len(coordinate_df)} rows")
    print(f"Columns: {coordinate_df.columns.tolist()}")
    print(f"\nFirst few rows:")
    print(coordinate_df.head())

# Read municipality names mapping
municipality_names_path = backend_data_dir / "municipality_names.json"
with open(municipality_names_path, 'r', encoding='utf-8') as f:
    municipality_names = json.load(f)

# Read municipality_in_system data
municipality_in_system_path = backend_data_dir / "municipality_in_system.json"
with open(municipality_in_system_path, 'r', encoding='utf-8') as f:
    municipality_in_system = json.load(f)

# Create lookups
in_system_lookup = {
    item['municipality_code']: item['in_system']
    for item in municipality_in_system
    if item.get('municipality_code') is not None
}

code_to_safe_name = {}
for safe_name, data in municipality_names.items():
    if data.get('municipality_code') is not None:
        code_to_safe_name[data['municipality_code']] = safe_name

# Identify coordinate file columns
coord_id_col = None
coord_path_col = None
coord_x_col = None
coord_y_col = None

if coordinate_df is not None:
    for col in coordinate_df.columns:
        col_lower = col.lower()
        if col_lower == '_id' or col_lower == 'id':
            coord_id_col = col
        if 'path' in col_lower or 'geometry' in col_lower or 'coords' in col_lower:
            coord_path_col = col
        if col_lower == '_x' or col_lower == 'x':
            coord_x_col = col
        if col_lower == '_y' or col_lower == 'y':
            coord_y_col = col

    print(f"\nIdentified columns in coordinate file:")
    print(f"  ID column: {coord_id_col}")
    print(f"  Path column: {coord_path_col}")
    print(f"  X column: {coord_x_col}")
    print(f"  Y column: {coord_y_col}")

# Create mapping: spmap_id -> path data
# Convert X/Y coordinates to SVG path strings
spmap_id_to_path = {}
min_x = float('inf')
min_y = float('inf')
max_x = float('-inf')
max_y = float('-inf')

# Track actual bounds after Y inversion
actual_min_x = float('inf')
actual_max_x = float('-inf')
actual_min_y = float('inf')
actual_max_y = float('-inf')

if coordinate_df is not None and coord_id_col and coord_x_col and coord_y_col:
    print("\nConverting coordinates to SVG paths...")
    
    # First pass: find bounding box of original coordinates
    valid_coords = coordinate_df[[coord_x_col, coord_y_col]].dropna()
    if len(valid_coords) > 0:
        min_x = float(valid_coords[coord_x_col].min())
        max_x = float(valid_coords[coord_x_col].max())
        min_y = float(valid_coords[coord_y_col].min())
        max_y = float(valid_coords[coord_y_col].max())
        print(f"  Original coordinate bounds: X=[{min_x:.0f}, {max_x:.0f}], Y=[{min_y:.0f}, {max_y:.0f}]")
        
        # Calculate Y-axis inversion: SVG has Y=0 at top, geographic has Y=0 at bottom
        # Invert Y: new_y = max_y + min_y - original_y
        y_range = max_y - min_y
    else:
        y_range = 0
    
    # Group coordinates by _ID
    for spmap_id in coordinate_df[coord_id_col].unique():
        if pd.isna(spmap_id):
            continue
        
        # Get all coordinates for this ID
        id_rows = coordinate_df[coordinate_df[coord_id_col] == spmap_id].copy()
        
        # Build SVG path from coordinates
        path_parts = []
        current_path = []
        
        for _, row in id_rows.iterrows():
            x = row[coord_x_col]
            y = row[coord_y_col]
            
            # NaN values separate different rings/polygons
            if pd.isna(x) or pd.isna(y):
                if current_path:
                    # Close current path and start new one
                    if len(current_path) > 0:
                        path_parts.append(' '.join(current_path) + ' Z')
                    current_path = []
            else:
                # Convert coordinates to SVG path format
                # Invert Y-axis: SVG has Y=0 at top, geographic coordinates have Y=0 at bottom
                inverted_y = max_y + min_y - y
                
                # Track actual bounds after inversion
                actual_min_x = min(actual_min_x, x)
                actual_max_x = max(actual_max_x, x)
                actual_min_y = min(actual_min_y, inverted_y)
                actual_max_y = max(actual_max_y, inverted_y)
                
                if not current_path:
                    # Move to first point
                    current_path.append(f'M {x:.2f} {inverted_y:.2f}')
                else:
                    # Line to next point
                    current_path.append(f'L {x:.2f} {inverted_y:.2f}')
        
        # Close last path if exists
        if current_path:
            path_parts.append(' '.join(current_path) + ' Z')
        
        # Combine all paths for this municipality (handles multipolygons)
        if path_parts:
            spmap_id_to_path[int(spmap_id)] = ' '.join(path_parts)
    
    print(f"  Converted {len(spmap_id_to_path)} municipalities to SVG paths")
    print(f"  Actual bounds after Y inversion: X=[{actual_min_x:.0f}, {actual_max_x:.0f}], Y=[{actual_min_y:.0f}, {actual_max_y:.0f}]")

# Export map data
map_data = []

if municipality_code_col and spmap_id_col:
    for _, row in spmapid_df.iterrows():
        mun_code = int(row[municipality_code_col]) if pd.notna(row[municipality_code_col]) else None
        spmap_id = row[spmap_id_col] if pd.notna(row[spmap_id_col]) else None
        
        if mun_code is None:
            continue
        
        # Get path data from coordinate file using spmap_id
        # Convert spmap_id to int for lookup
        spmap_id_int = int(spmap_id) if spmap_id is not None and pd.notna(spmap_id) else None
        path_data = spmap_id_to_path.get(spmap_id_int) if spmap_id_int else None
        
        # Get safe_name from lookup
        safe_name = code_to_safe_name.get(mun_code)
        
        # Get in_system status
        in_system = in_system_lookup.get(mun_code, False)
        
        # Get proper name
        proper_name = None
        if safe_name and safe_name in municipality_names:
            proper_name = municipality_names[safe_name].get('proper_name')
        
        map_data.append({
            'municipality_code': mun_code,
            'safe_name': safe_name,
            'proper_name': proper_name,
            'in_system': in_system,
            'path': path_data,
            'spmap_id': int(spmap_id) if spmap_id is not None and pd.notna(spmap_id) else None,
        })

# Calculate viewBox from actual bounds (after Y inversion)
# Ensure equal padding on all sides for proper centering
viewBox = None
if actual_min_x != float('inf') and actual_max_x != float('-inf'):
    # Calculate content dimensions
    content_width = actual_max_x - actual_min_x
    content_height = actual_max_y - actual_min_y
    
    # Minimal horizontal padding (left/right) - just enough to avoid edge clipping
    padding_x = max(content_width * 0.005, 1.0)
    # More generous vertical padding (up/down)
    padding_y = content_height * 0.03  # 3% vertical padding
    
    # Calculate viewBox centered around content with asymmetric padding
    viewBox = {
        'x': actual_min_x - padding_x,
        'y': actual_min_y - padding_y,
        'width': content_width + (padding_x * 2),
        'height': content_height + (padding_y * 2),
    }
    print(f"\nCalculated viewBox: {viewBox['x']:.0f} {viewBox['y']:.0f} {viewBox['width']:.0f} {viewBox['height']:.0f}")
    print(f"  Content bounds: X=[{actual_min_x:.0f}, {actual_max_x:.0f}], Y=[{actual_min_y:.0f}, {actual_max_y:.0f}]")
    print(f"  Padding: X={padding_x:.0f}, Y={padding_y:.0f}")
    print(f"  Left padding: {padding_x:.0f}, Right padding: {viewBox['width'] - content_width - padding_x:.0f}")

# Save to frontend public directory
frontend_public_dir.mkdir(parents=True, exist_ok=True)
map_data_file = frontend_public_dir / "municipality_map_data.json"

with open(map_data_file, 'w', encoding='utf-8') as f:
    json.dump(map_data, f, ensure_ascii=False, indent=2)

# Also save viewBox metadata
if viewBox:
    viewbox_file = frontend_public_dir / "municipality_map_viewbox.json"
    with open(viewbox_file, 'w', encoding='utf-8') as f:
        json.dump(viewBox, f, indent=2)
    print(f"✓ Created {viewbox_file}")
    
    # Export as SVG for quick visual inspection
    svg_file = frontend_public_dir / "municipality_map.svg"
    with open(svg_file, 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewBox["x"]:.2f} {viewBox["y"]:.2f} {viewBox["width"]:.2f} {viewBox["height"]:.2f}" style="background: #f5f5f5;">\n')
        f.write('  <g>\n')
        
        # Write all paths
        for municipality in map_data:
            if municipality.get('path'):
                is_in_system = municipality.get('in_system', False)
                fill_color = 'hsl(38 92% 53% / 0.15)' if is_in_system else '#ffffff'
                stroke_color = 'hsl(38 92% 53%)' if is_in_system else 'transparent'
                stroke_width = '1.5' if is_in_system else '0'
                
                f.write(f'    <path d="{municipality["path"]}" ')
                f.write(f'fill="{fill_color}" ')
                f.write(f'stroke="{stroke_color}" ')
                f.write(f'stroke-width="{stroke_width}" ')
                f.write(f'opacity="0.7" />\n')
        
        f.write('  </g>\n')
        f.write('</svg>\n')
    print(f"✓ Created {svg_file}")

print(f"\n✓ Created {map_data_file}")
print(f"  Exported {len(map_data)} municipalities")
print(f"  {sum(1 for m in map_data if m['in_system'])} municipalities in system")
print(f"  {sum(1 for m in map_data if m['path'])} municipalities with path data")

# Also create a simplified version with just in-system municipalities
in_system_map_data = [m for m in map_data if m['in_system']]
in_system_file = frontend_public_dir / "municipality_map_in_system.json"

with open(in_system_file, 'w', encoding='utf-8') as f:
    json.dump(in_system_map_data, f, ensure_ascii=False, indent=2)

print(f"✓ Created {in_system_file}")
print(f"  Contains {len(in_system_map_data)} municipalities in system")

if sum(1 for m in map_data if m['path']) == 0:
    print("\n⚠ Warning: No path data found!")
    print("  You need to download the coordinate file from:")
    print("  https://www.stathelp.se/sv/spmap_sweden_sv.html")
    print("  Save it as 'swecoord_normal.dta' or 'swecoord_cutouts.dta' in backend/data/")

print("\nDone!")
