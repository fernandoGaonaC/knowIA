export function formatearNumero(valor: number): string {
  return new Intl.NumberFormat("es-ES").format(valor);
}

/** Devuelve el nombre del archivo sin la ruta completa. */
export function nombreArchivo(ruta: string): string {
  const partes = ruta.split(/[\\/]/);
  return partes[partes.length - 1] || ruta;
}

/** Recorta un texto largo sin cortar palabras a la mitad. */
export function resumirTexto(texto: string, maximo = 420): string {
  if (texto.length <= maximo) return texto;
  const recorte = texto.slice(0, maximo);
  const ultimoEspacio = recorte.lastIndexOf(" ");
  return `${recorte.slice(0, ultimoEspacio > maximo * 0.6 ? ultimoEspacio : maximo).trimEnd()}…`;
}
