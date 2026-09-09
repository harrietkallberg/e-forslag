CREATE TABLE decision_mappings (
  id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  municipality_safe_name text REFERENCES municipalities(safe_name) ON DELETE CASCADE,
  raw_label text NOT NULL, -- Texten exakt som den står hos kommunen
  category text NOT NULL,  -- 'approved', 'denied', 'low_votes', 'disqualified', 'pending'
  progress_num int NOT NULL, -- 1, 3 eller 4
  created_at timestamp with time zone DEFAULT timezone('utc'::text, now()) NOT NULL,
  
  -- Förhindra dubbletter: Samma label kan bara ha en mappning per kommun
  UNIQUE(municipality_safe_name, raw_label)
);