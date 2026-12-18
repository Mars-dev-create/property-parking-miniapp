export type QueryValue = string | number | boolean | null | undefined;

export function withQuery(
  path: `/${string}`,
  params: Record<string, QueryValue>,
): `/${string}` {
  const query = Object.entries(params)
    .filter((entry): entry is [string, string | number | boolean] => {
      const value = entry[1];
      return value !== undefined && value !== null && value !== "";
    })
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`)
    .join("&");
  return query ? `${path}?${query}` : path;
}
