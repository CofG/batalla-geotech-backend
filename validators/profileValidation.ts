import type { CandidateProfile } from '../types/recruitment.ts';

/**
 * Checks whether a candidate profile has every mandatory field completed.
 * Shared across frontend and backend with zero DOM or database dependencies.
 */
export function isCandidateProfileComplete(
  profile: Partial<CandidateProfile> | null | undefined
): boolean {
  if (!profile) return false;
  const hasBase =
    Boolean(profile.firstName?.trim()) &&
    Boolean(profile.lastName?.trim()) &&
    Boolean(profile.email?.trim()) &&
    Boolean(profile.phone?.trim()) &&
    Boolean(profile.gender?.trim()) &&
    Boolean(profile.birthDate?.trim()) &&
    Boolean(profile.cityResidence?.trim()) &&
    Boolean(profile.disabilityDeclaration?.trim());

  if (!hasBase) return false;
  if (profile.disabilityDeclaration === 'Con discapacidad declarada') {
    return Boolean(profile.disabilityDetails?.trim());
  }
  return true;
}
