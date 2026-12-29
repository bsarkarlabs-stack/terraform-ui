import type { CSSProperties } from "react";

// The Operation radio group of the New change form (C4-1, C4-2). Shared by the form and its layout test.
//
// Not a .field block: the .field rules make every input 100% wide and every label a bold block, which pushed the radio
// buttons to the right edge, away from their labels (DEF-01). The row styles are set here, so each radio sits beside
// its label on desktop and on 390 px phones.
export const OPERATION_FIELDSET: CSSProperties = { border: 0, padding: 0, margin: 0, minWidth: 0 };
export const OPERATION_LEGEND: CSSProperties = { fontSize: 13, fontWeight: 600, marginBottom: 4, padding: 0 };
export const OPERATION_CHOICE: CSSProperties = {
  display: "flex",
  alignItems: "center",
  gap: 8,
  fontSize: 14,
  fontWeight: 400,
  marginBottom: 6,
  cursor: "pointer",
};
export const OPERATION_RADIO: CSSProperties = { width: "auto", margin: 0, flex: "none" };

export type Operation = "create" | "modify";

export function OperationChoice({
  operation,
  onChange,
}: {
  operation: Operation;
  onChange: (operation: Operation) => void;
}) {
  return (
    <fieldset style={OPERATION_FIELDSET}>
      <legend style={OPERATION_LEGEND}>Operation</legend>
      <label style={OPERATION_CHOICE}>
        <input
          type="radio"
          name="operation"
          value="create"
          checked={operation === "create"}
          onChange={() => onChange("create")}
          style={OPERATION_RADIO}
        />
        Create a new resource
      </label>
      <label style={OPERATION_CHOICE}>
        <input
          type="radio"
          name="operation"
          value="modify"
          checked={operation === "modify"}
          onChange={() => onChange("modify")}
          style={OPERATION_RADIO}
        />
        Modify an existing resource
      </label>
    </fieldset>
  );
}
