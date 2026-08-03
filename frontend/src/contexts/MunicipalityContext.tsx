// src/contexts/MunicipalityContext.tsx
import React, { createContext, useContext, useState } from 'react';

const HEMKOMMUN_KEY = 'hemkommun';
const HEMKOMMUN_NAME_KEY = 'hemkommunProper';
/** Legacy keys — read once for migration, then written under Hemkommun keys. */
const LEGACY_SAFE_KEY = 'selectedMunicipality';
const LEGACY_PROPER_KEY = 'selectedMunicipalityProper';

function readStored(key: string, legacyKey: string): string {
  const current = localStorage.getItem(key);
  if (current) {
    localStorage.removeItem(legacyKey);
    return current;
  }
  const legacy = localStorage.getItem(legacyKey);
  if (legacy) {
    localStorage.setItem(key, legacy);
    localStorage.removeItem(legacyKey);
    return legacy;
  }
  return '';
}

interface MunicipalityContextType {
  hemkommun: string;       // safe_name
  hemkommunName: string;   // display name
  setHemkommun: (safeName: string, proper: string) => void;
}

const MunicipalityContext = createContext<MunicipalityContextType | undefined>(undefined);

export const MunicipalityProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [hemkommun, setHemkommunState] = useState(() => readStored(HEMKOMMUN_KEY, LEGACY_SAFE_KEY));
  const [hemkommunName, setHemkommunName] = useState(() => readStored(HEMKOMMUN_NAME_KEY, LEGACY_PROPER_KEY));

  const setHemkommun = (safeName: string, proper: string) => {
    setHemkommunState(safeName);
    setHemkommunName(proper);
    localStorage.setItem(HEMKOMMUN_KEY, safeName);
    localStorage.setItem(HEMKOMMUN_NAME_KEY, proper);
    localStorage.removeItem(LEGACY_SAFE_KEY);
    localStorage.removeItem(LEGACY_PROPER_KEY);
  };

  return (
    <MunicipalityContext.Provider value={{ hemkommun, hemkommunName, setHemkommun }}>
      {children}
    </MunicipalityContext.Provider>
  );
};

export const useMunicipality = () => {
  const context = useContext(MunicipalityContext);
  if (!context) throw new Error('useMunicipality must be used within Provider');
  return context;
};
