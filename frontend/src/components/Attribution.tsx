/** Credits for the data shown. The basemap's own credit is on the map. */
export function Attribution() {
  return (
    <p className="attribution">
      Routes and place search © TomTom · Weather data by{' '}
      <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">
        Open-Meteo.com
      </a>{' '}
      · City names from{' '}
      <a href="https://www.geonames.org/" target="_blank" rel="noreferrer">
        GeoNames
      </a>{' '}
      · Place search also by Photon
    </p>
  )
}
