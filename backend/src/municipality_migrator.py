import os
import json
import pandas as pd
from pathlib import Path
from dotenv import load_dotenv
from supabase import create_client

class MunicipalityMigrator:
    def __init__(self):
        # --- Environment Setup ---
        # Path to the directory where THIS file lives (src/)
        self.current_dir = Path(__file__).parent
        self.project_root = self.current_dir.parent
        env_path = self.project_root / ".env.local"
        load_dotenv(env_path)
        self.data_path = self.project_root / "data"
        self.supabase = create_client(
            os.environ["SUPABASE_URL"], 
            os.environ["SUPABASE_SERVICE_ROLE_KEY"]
        )
        
        # Initialize lookup storage
        self.code_to_old_safe = {}
        self.in_system_lookup = {}
        self.decisions_lookup = {}
        self.threshold_lookup = {}
        self.urls_map = {}

    @staticmethod
    def generate_safe_slug(proper_name, code):
        """Standardizes names for URLs to prevent collisions."""
        trans_map = str.maketrans({
            'Å': 'A', 'å': 'a', 'Ä': 'A', 'ä': 'a', 'Ö': 'O', 'ö': 'o'
        })
        clean_name = proper_name.translate(trans_map).lower().replace(" ", "")
        return f"{clean_name}-{code}"

    def load_metadata(self):
        """Loads all JSON and Text files into lookup dictionaries."""
        # 1. Bridge: Old Safe Name -> Code
        with open(self.data_path / "municipality_names.json", 'r', encoding='utf-8') as f:
            names_data = json.load(f)
            self.code_to_old_safe = {v['municipality_code']: k for k, v in names_data.items()}

        # 2. In-System status
        with open(self.data_path / "municipality_in_system.json", 'r', encoding='utf-8') as f:
            in_system_list = json.load(f)
            self.in_system_lookup = {
                int(item['municipality_code']): item.get('in_system', False) 
                for item in in_system_list
            }

        # 3. Decisions
        with open(self.data_path / "unique_decisions.json", 'r', encoding='utf-8') as f:
            decisions_data = json.load(f).get('municipalities', {})
            self.decisions_lookup = {k: v for k, v in decisions_data.items() if k in self.code_to_old_safe.values()}

        # 4. Thresholds
        with open(self.data_path / "voting_thresholds.json", 'r', encoding='utf-8') as f:
            threshold_data = json.load(f).get("thresholds", {})
            self.threshold_lookup = {k: v for k, v in threshold_data.items() if k in self.code_to_old_safe.values()}

        # 5. URLs from TXT file
        url_file = self.data_path / "listedURLS.txt"
        if url_file.exists():
            with open(url_file, 'r') as f:
                for line in f:
                    if '=' in line:
                        key_part, url = line.strip().split('=', 1)
                        key_part = key_part.strip()
                        url_clean = url.strip().split('?')[0]

                        base_name = key_part.replace("_active", "").replace("_archived", "").strip()
                        if base_name not in self.urls_map:
                            self.urls_map[base_name] = {}

                        if "_active" in key_part:
                            self.urls_map[base_name]['active'] = url_clean
                        elif "_archived" in key_part:
                            self.urls_map[base_name]['archived'] = url_clean

                        if '/forslag/' in url_clean:
                            root_part = url_clean.split('/forslag/')[0]
                            self.urls_map[base_name]['base_url'] = f"{root_part}/forslag/"

    def run_migration(self):
        """Executes the loop over the Stata files and upserts to Supabase."""
        self.load_metadata()
        
        df_ids = pd.read_stata(self.data_path / "spmapid.dta")
        df_coords = pd.read_stata(self.data_path / "swecoord_normal.dta")

        print("🚀 Processing 290 municipalities...")

        for _, row in df_ids.iterrows():
            code = int(row['municipality_code'])
            spmap_id = row['spmapid_swemap_normal']
            proper_name = row['municipality_name']

            # Coord processing
            points = df_coords[df_coords['_ID'] == spmap_id].dropna(subset=['_X', '_Y'])
            if points.empty:
                print(f"⚠️ Skipping {proper_name}: No coordinates.")
                continue

            cx, cy = points['_X'].mean(), points['_Y'].mean()
            coords_list = [f"{int(p['_X'])},{int(p['_Y'])}" for _, p in points.iterrows()]
            
            # Mapping
            new_slug = self.generate_safe_slug(proper_name, code)
            old_safe = self.code_to_old_safe.get(code)
            
            mun_decisions = self.decisions_lookup.get(old_safe, {}) if old_safe else {}
            mun_urls = self.urls_map.get(old_safe, {}) if old_safe else {}
            mun_threshold = self.threshold_lookup.get(old_safe, {}) if old_safe else {}

            payload = {
                "municipality_code": code,
                "safe_name": new_slug,
                "proper_name": proper_name,
                "center_x": float(cx),
                "center_y": float(cy),
                "coordinates": "M " + " L ".join(coords_list),
                "in_system": self.in_system_lookup.get(code, False),
                "active_url": mun_urls.get("active"),
                "archived_url": mun_urls.get("archived"),
                "base_url": mun_urls.get("base_url"),
                "unique_decisions": mun_decisions.get("unique_decisions"),
                "categorized_decisions": mun_decisions.get("categorized"),
                "voting_threshold": mun_threshold.get("threshold", 0),
                "voting_threshold_manually_verified": mun_threshold.get("manually_verified", False)
            }

            try:
                self.supabase.table("municipalities").upsert(payload).execute()
                status = "✅" if payload["in_system"] else "⚪"
                print(f"{status} Synced: {proper_name}")
            except Exception as e:
                print(f"❌ Failed {proper_name}: {e}")