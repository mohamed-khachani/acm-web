import defaultPhoto from '../assets/grupos-taller.jpg';
import pythonPhoto from '../assets/grupos-python.jpg';
import securityPhoto from '../assets/grupos-ciberseguridad.jpg';
import gamePhoto from '../assets/grupos-gamedev.jpg';
import hardwarePhoto from '../assets/grupos-hardware.jpg';
import aiPhoto from '../assets/grupos-ia.jpg';
import webPhoto from '../assets/grupos-web.jpg';

const photos: Record<string, ImageMetadata> = {
  python: pythonPhoto,
  ciberseguridad: securityPhoto,
  gamedev: gamePhoto,
  hardware: hardwarePhoto,
  'inteligencia-artificial': aiPhoto,
  'desarrollo-y-algoritmia': webPhoto,
};

export const groupPhoto = (slug: string) => photos[slug] ?? defaultPhoto;
