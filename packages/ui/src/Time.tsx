/** Shows a time of the server in the zone of the browser. */
export function Time({ value }: { value: string }) {
  return <time dateTime={value}>{new Date(value).toLocaleString()}</time>;
}
