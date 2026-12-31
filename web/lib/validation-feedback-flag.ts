// F06: the correction feedback panel is behind the validation_feedback flag (D-035). The flag is defined by the API
// (api/app/feature_flags.py, owned by the Laptop 1 lead). The API lists only the flags it knows, so until the flag is
// added there the answer is "off" and the panel stays hidden. Nothing here changes a flag default.
import { apiGet } from "./api/client";

export const VALIDATION_FEEDBACK_FLAG = "validation_feedback";

// Only a literal true turns a flag on. A missing name, a string or any other value is off.
export function flagIsOn(features: Record<string, unknown>, name: string): boolean {
  return features[name] === true;
}

// Off when the API does not answer.
export async function validationFeedbackEnabled(): Promise<boolean> {
  const result = await apiGet<Record<string, unknown>>("/api/v1/features");
  return result.ok && flagIsOn(result.data, VALIDATION_FEEDBACK_FLAG);
}
