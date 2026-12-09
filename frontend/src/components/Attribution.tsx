/** Credits for the data shown. The basemap's own credit is on the map. */
export function Attribution() {
  return (
    <p className="attribution">
      Routes © TomTom · Weather data by{' '}
      <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">
        Open-Meteo.com
      </a>{' '}
      · Place search by Photon · City names from{' '}
      <a href="https://www.geonames.org/" target="_blank" rel="noreferrer">
        GeoNames
      </a>
    </p>
  )
}
