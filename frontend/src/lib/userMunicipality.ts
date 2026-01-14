const USER_MUNICIPALITY_KEY = 'medborgarforslag_user_municipality'

export function getUserMunicipality(): string {
  let municipality = localStorage.getItem(USER_MUNICIPALITY_KEY)
  if (!municipality) {
    municipality = 'goteborg' // Default to Göteborg
    localStorage.setItem(USER_MUNICIPALITY_KEY, municipality)
  }
  return municipality
}

export function setUserMunicipality(municipality: string): void {
  localStorage.setItem(USER_MUNICIPALITY_KEY, municipality)
}

export function clearUserMunicipality(): void {
  localStorage.removeItem(USER_MUNICIPALITY_KEY)
}

