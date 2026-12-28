import Link from "next/link";

const resources = [
  { name: "Private subnet in existing VPC", status: "Available (preview only)", href: "/catalog/subnet" },
  { name: "EC2 instance (new stack)", status: "Planned (M6)", href: null },
  { name: "Security group rule change", status: "Planned (M6)", href: null },
  { name: "VPC, EKS, databases", status: "Not in scope", href: null },
];

export default function CatalogPage() {
  return (
    <>
      <h1>Resource catalog</h1>
      <p className="subtitle">Reviewed resource types only. Each one needs a form definition and validation rules first.</p>
      <table>
        <thead>
          <tr>
            <th>Resource</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {resources.map((r) => (
            <tr key={r.name}>
              <td>{r.href ? <Link href={r.href}>{r.name}</Link> : r.name}</td>
              <td>{r.status}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
