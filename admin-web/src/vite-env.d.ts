/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
  readonly VITE_FIREBASE_API_KEY?: string;
  readonly VITE_FIREBASE_AUTH_EMULATOR_HOST?: string;
  readonly VITE_ENABLE_DEMO?: string;
  /** Demo preview only: the UrbanATC-CityBlueprint server (signed in, the map comes from the API). */
  readonly VITE_CITY_BLUEPRINT_URL?: string;
}
