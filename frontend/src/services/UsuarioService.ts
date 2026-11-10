import axios from "axios";
import type { Usuario } from "../types/Usuario";

const api = "http://localhost:8000/api/usuario/";

const UsuarioService = {
  obtenerUsuario: async () => {
    return await axios.get<Usuario[]>(api).then((response) => response.data);
  },

  crearUsuario: async (usuario: Usuario) => {
    return await axios.post<Usuario>(api, usuario).then((response) => response.data);
  },

  actualizarUsuario: async (usuario: Usuario) => {
    return await axios
      .put(`${api}${usuario.id}/`, usuario)
      .then((response) => response.data);
  },

  eliminarUsuario: async (usuarioId: number) => {
    return await axios.delete(`${api}${usuarioId}/`).then((response) => response.data);
  },
};

export default UsuarioService;