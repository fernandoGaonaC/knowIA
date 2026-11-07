export type Colaborador = {
  id: number;
  nombre: string;
  email: string;
};

export type RegistroColaborador = {
  nombre: string;
  email: string;
  password: string;
};

export interface ColaboradoresRepository {
  registrar(datos: RegistroColaborador): Promise<Colaborador>;
}
