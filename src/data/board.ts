export interface BoardMember {
  role: string;
  name: string;
  /** Import an image from src/assets/ and use its .src, or use a public image URL. */
  photo?: string;
  linkedin?: string;
  github?: string;
  email?: string;
  website?: string;
}

// Add the names, images and links when the current board has confirmed them.
export const board: BoardMember[] = [
  { role: 'Presidencia', name: '' },
  { role: 'Vicepresidencia', name: '' },
  { role: 'Secretaría', name: '' },
  { role: 'Tesorería', name: '' },
];
