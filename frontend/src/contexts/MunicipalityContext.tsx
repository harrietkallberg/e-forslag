// src/contexts/MunicipalityContext.tsx
import React, { createContext, useContext, useState } from 'react';

interface MunicipalityContextType {
  municipality: string;   // The safe_name (slug)
  properName: string;     // The display name
  setMunicipality: (safeName: string, proper: string) => void;
}

const MunicipalityContext = createContext<MunicipalityContextType | undefined>(undefined);

export const MunicipalityProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [municipality, setMunicipalityState] = useState(() => localStorage.getItem('selectedMunicipality') || '');
  const [properName, setProperName] = useState(() => localStorage.getItem('selectedMunicipalityProper') || '');

  const setMunicipality = (safeName: string, proper: string) => {
    setMunicipalityState(safeName);
    setProperName(proper);
    localStorage.setItem('selectedMunicipality', safeName);
    localStorage.setItem('selectedMunicipalityProper', proper);
  };

  return (
    <MunicipalityContext.Provider value={{ municipality, properName, setMunicipality }}>
      {children}
    </MunicipalityContext.Provider>
  );
};

export const useMunicipality = () => {
  const context = useContext(MunicipalityContext);
  if (!context) throw new Error('useMunicipality must be used within Provider');
  return context;
};