export const links = {
  email: 'acm@alumnos.fi.upm.es',
  github: 'https://github.com/acm-upm',
  telegram: 'https://t.me/acmupm',
  instagram: 'https://www.instagram.com/acmupm/',
  youtube: 'https://www.youtube.com/user/acmfiupm/videos',
  twitch: 'https://www.twitch.tv/acmupm',
  // Change this place or address to update both the embedded map and its link.
  mapQuery: 'Escuela Técnica Superior de Ingenieros Informáticos UPM, Campus de Montegancedo, Madrid',
} as const;

export const mapLinks = {
  embed: `https://maps.google.com/maps?q=${encodeURIComponent(links.mapQuery)}&output=embed`,
  open: `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(links.mapQuery)}`,
};

// Text shown under each contact icon; update it alongside the relevant link.
export const contactDetails = {
  telegram: '@acmupm', instagram: '@acmupm', github: 'acm-upm',
  youtube: 'ACM FI UPM', twitch: 'ACM UPM',
} as const;
