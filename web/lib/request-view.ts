import { RequestState } from "./mock-data";

// Which state badge style to use. Kept here so every page shows the same colours.
export function stateTone(state: RequestState): "neutral" | "working" | "attention" | "good" | "bad" {
  switch (state) {
    case "Completed":
    case "Validated":
      return "good";
    case "Failed":
    case "Rejected":
      return "bad";
    case "NeedsCorrection":
    case "AwaitingApproval":
      return "attention";
    case "Claimed":
    case "CodeReady":
    case "Applying":
      return "working";
    default:
      return "neutral";
  }
}
