// Which target the network forms (subnet, security group) open with. A target named in the URL is kept, even when it
// has no VPC. Otherwise the first target that has a VPC is chosen, so the form does not open empty.
import type { ApiResult } from "./api/client";

export async function pickNetworkTarget<T extends { key: string }, V>(
  targets: readonly [T, ...T[]],
  requested: string | undefined,
  load: (key: string) => Promise<ApiResult<V[]>>,
): Promise<{ target: T; vpcs: ApiResult<V[]>; unknownRequested: boolean }> {
  const named = targets.find((t) => t.key === requested);
  if (named) return { target: named, vpcs: await load(named.key), unknownRequested: false };
  const unknownRequested = requested !== undefined && requested !== "";
  let fallback: ApiResult<V[]> | null = null;
  for (const target of targets) {
    const vpcs = await load(target.key);
    if (vpcs.ok && vpcs.data.length > 0) return { target, vpcs, unknownRequested };
    fallback ??= vpcs;
  }
  return { target: targets[0], vpcs: fallback!, unknownRequested };
}
