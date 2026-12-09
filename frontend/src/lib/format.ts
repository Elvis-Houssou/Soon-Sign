const TZ = "Africa/Abidjan";
const day = new Intl.DateTimeFormat("fr-FR", { timeZone: TZ, day: "numeric", month: "short", year: "numeric" });
const time = new Intl.DateTimeFormat("fr-FR", { timeZone: TZ, hour: "2-digit", minute: "2-digit" });

// A bare YYYY-MM-DD is a calendar date: read it at noon UTC so no time zone moves it to another day.
const parse = (iso: string) => new Date(/^\d{4}-\d{2}-\d{2}$/.test(iso) ? `${iso}T12:00:00Z` : iso);

export const formatDate = (iso: string) => day.format(parse(iso));
export const formatDateTime = (iso: string) => `${formatDate(iso)}, ${time.format(parse(iso))}`;
