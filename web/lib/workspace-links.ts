// Links to a claimed workspace folder. Pure rules: no I/O. "Open in Cursor" is offered only when this installation
// has a host folder configured (same machine as Cursor); otherwise only the relative path is shown.

export type WorkspaceLinks = {
  relativePath: string; // work/<request code>, relative to the installation's folder
  absolutePath: string | null; // the host path, when SBE_HOST_WORK_DIR is set and valid
  cursorUrl: string | null; // cursor://file/... , only with an absolute path
};

const FOLDER = /^req-[0-9a-f]{8}$/;

export function workspaceLinks(folder: string, hostWorkDir: string | null | undefined): WorkspaceLinks | null {
  if (!FOLDER.test(folder)) return null;
  const relativePath = `work/${folder}`;
  const host = (hostWorkDir ?? "").trim();
  if (!isAbsoluteHostPath(host) || host.includes("..")) {
    return { relativePath, absolutePath: null, cursorUrl: null };
  }
  const separator = host.includes("\\") ? "\\" : "/";
  const base = host.replace(/[\\/]+$/, "");
  const absolutePath = `${base}${separator}${folder}`;
  const forward = absolutePath.replace(/\\/g, "/");
  return { relativePath, absolutePath, cursorUrl: `cursor://file/${encodeURI(forward).replace(/^\/+/, "")}` };
}

function isAbsoluteHostPath(value: string): boolean {
  return /^[A-Za-z]:[\\/]/.test(value) || /^\//.test(value);
}
