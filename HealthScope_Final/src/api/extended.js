// New read-only APIs from Final Project Report, sections 10.11 and 10.14.
import client, { clean } from './client';
const get = (path, params) => client.get(path, {params: clean(params)}).then(r => r.data);
const enc = encodeURIComponent;
export const extended = {
  list: (path, params) => get(path, params),
  detail: (path, id) => get(`${path}/${enc(id)}`),
  centresSummary: () => get('/centres/summary'),
  centresByCity: () => get('/analytics/centres-by-city'),
  packagePrices: () => get('/analytics/package-prices'),
  facilityOfferings: id => get(`/facilities/${enc(id)}/offerings`),
  collections: () => get('/data/collections'),
  collection: (db, name, params) => get(`/data/${enc(db)}/${enc(name)}`, params),
  schema: (db, name) => get(`/data/${enc(db)}/${enc(name)}/schema`),
  document: (db, name, id) => get(`/data/${enc(db)}/${enc(name)}/${enc(id)}`),
  coverage: () => get('/lab-manual/coverage'),
  cluster: () => get('/lab-manual/cluster'),
  views: () => get('/lab-manual/views'),
  viewFacilities: params => get('/lab-manual/views/facilities',params),
  indexes: (db, name) => get(`/lab-manual/indexes/${enc(db)}/${enc(name)}`),
};
