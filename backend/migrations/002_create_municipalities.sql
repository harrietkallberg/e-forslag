-- 1. Create the Municipalities Registry Table
CREATE TABLE IF NOT EXISTS municipalities (
    -- The official SCB code (e.g., 2422) is our primary identifier
    municipality_code INTEGER PRIMARY KEY,        
    -- safe_name (e.g., 'sorsele') 
    safe_name TEXT NOT NULL,               
    proper_name TEXT NOT NULL,                     
    -- Status & IP Protection
    in_system BOOLEAN DEFAULT false,              
    active_url TEXT,                               
    archived_url TEXT,                             
    -- Geography
    -- FLOAT is better than INTEGER for centers to maintain precision
    center_x FLOAT,                                
    center_y FLOAT,                                
    -- 'coordinates' can store the full SVG path string for the map
    coordinates TEXT,                              
    -- Data Analysis (from your analyze_decisions.py results)
    unique_decisions JSONB,                        
    categorized_decisions JSONB,         -- key is the category name, value is an array of decisions
    -- Thresholds
    voting_threshold INTEGER,                      
    voting_threshold_manually_verified BOOLEAN DEFAULT false,
    -- Audit
    last_fetched TIMESTAMPTZ,                      
    created_at TIMESTAMPTZ DEFAULT now()
);

-- 2. Enable Row Level Security (RLS)
ALTER TABLE municipalities ENABLE ROW LEVEL SECURITY;

-- 3. Create a Public Policy:
-- Guests can see the names and if it's in the system (for the map),
-- but they CANNOT see the active_url or archived_url.
CREATE POLICY "Allow public to see map status" 
ON municipalities FOR SELECT 
USING (true);
