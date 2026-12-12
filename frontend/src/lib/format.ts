/** Human wording for an estimated wait in minutes. */
export function formatWait(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return '-';
  if (minutes <= 0) return 'No wait';
  if (minutes < 60) return `About ${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest === 0 ? `About ${hours} h` : `About ${hours} h ${rest} min`;
}

export function formatPeople(count: number): string {
  return count === 1 ? '1 person' : `${count} people`;
}
