"use client";

// Link one repository reference to a named local source from the installation's registry (D6). Names only: the
// portal never sees or sends a path. The server checks the name again and refuses an unknown one.
import { useState, useTransition } from "react";
import { linkRepositorySourceAction } from "@/app/accounts/actions";

export function LinkSourceForm({
  slug,
  label,
  current,
  names,
}: {
  slug: string;
  label: string;
  current: string | null;
  names: string[];
}) {
  const [value, setValue] = useState(current ?? "");
  const [message, setMessage] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function save() {
    startTransition(async () => {
      const result = await linkRepositorySourceAction({ slug, label, sourceName: value === "" ? null : value });
      setMessage(result.ok ? "Saved." : result.message);
    });
  }

  return (
    <div>
      <label>
        Linked source for {label}
        <select value={value} onChange={(event) => setValue(event.target.value)} disabled={pending}>
          <option value="">Not linked</option>
          {names.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </label>{" "}
      <button type="button" onClick={save} disabled={pending}>
        Save link
      </button>
      {message ? <p role="status">{message}</p> : null}
    </div>
  );
}
