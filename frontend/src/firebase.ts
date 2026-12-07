import { initializeApp } from 'firebase/app';
import { connectAuthEmulator, getAuth } from 'firebase/auth';

const env = import.meta.env;
const projectId = env.VITE_FIREBASE_PROJECT_ID;
const emulator = env.VITE_FIREBASE_AUTH_EMULATOR_URL;

export const configured = Boolean(projectId && (
  emulator
    ? env.DEV && projectId.startsWith('demo-') && emulator === 'http://127.0.0.1:9099'
    : env.VITE_FIREBASE_API_KEY && env.VITE_FIREBASE_AUTH_DOMAIN && !projectId.startsWith('demo-')
));

export const auth = configured ? getAuth(initializeApp({
  projectId,
  authDomain: env.VITE_FIREBASE_AUTH_DOMAIN,
  apiKey: env.VITE_FIREBASE_API_KEY || 'local-emulator',
})) : null;

if (auth && emulator) connectAuthEmulator(auth, emulator);
