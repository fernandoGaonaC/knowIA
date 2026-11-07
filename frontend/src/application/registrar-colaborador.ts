import type { ColaboradoresRepository, RegistroColaborador } from "@/src/domain/colaboradores";

export function crearRegistroColaborador(repository: ColaboradoresRepository) {
  return async (datos: RegistroColaborador) => {
    const nombre = datos.nombre.trim();
    const email = datos.email.trim().toLowerCase();
    if (!nombre || nombre.length > 120) {
      throw new Error("Ingresa un nombre de hasta 120 caracteres.");
    }
    if (email.length > 254 || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
      throw new Error("Ingresa un correo electrónico válido.");
    }
    if (datos.password.length < 8 || datos.password.length > 128) {
      throw new Error("La contraseña debe tener entre 8 y 128 caracteres.");
    }
    return repository.registrar({ nombre, email, password: datos.password });
  };
}
