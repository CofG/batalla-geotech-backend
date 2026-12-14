import { initializeApp, getApps } from 'firebase-admin/app';
import { getAuth } from 'firebase-admin/auth';
import firebaseProject from './firebaseProject.json' with { type: 'json' };

const projectId = process.env['FIREBASE_PROJECT_ID']?.trim() || firebaseProject.projectId;

const adminApp =
  getApps().length === 0
    ? initializeApp({
        projectId,
      })
    : getApps()[0];

export const adminAuth = getAuth(adminApp);
