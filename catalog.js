import { scenes } from './public/worlds.js'
export const name = 'World Without Light Pollution'
export const items = scenes.map(({ id, label, teach, ...controls }) => ({
  id,
  name: label,
  description: teach,
  model: '/models/' + id + '.glb',
  thumbnail: '/textures/thumb-' + id + '.jpg',
  url: '/lumens?scene=' + id,
  ...controls,
}))
