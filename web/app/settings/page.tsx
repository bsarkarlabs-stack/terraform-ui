import { integrations, project, targets } from "@/lib/mock-data";

export default function SettingsPage() {
  return (
    <>
      <h1>Project settings</h1>
      <p className="subtitle">{project.name}. Read-only view. No secret values are stored or shown here.</p>

      <h2>Targets (from project registry, mock)</h2>
      <table>
        <thead>
          <tr>
            <th>Name</th>
            <th>Environment</th>
            <th>Region</th>
          </tr>
        </thead>
        <tbody>
          {targets.map((t) => (
            <tr key={t.id}>
              <td>{t.label}</td>
              <td>{t.environment}</td>
              <td>{t.region}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2>Integrations</h2>
      <table>
        <thead>
          <tr>
            <th>Integration</th>
            <th>Status</th>
            <th>Note</th>
          </tr>
        </thead>
        <tbody>
          {integrations.map((i) => (
            <tr key={i.name}>
              <td>{i.name}</td>
              <td>
                <span className="badge">{i.status}</span>
              </td>
              <td>{i.note}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
