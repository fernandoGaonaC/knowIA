import { crearConexionChat } from "./application/conectar-chat";
import { crearRegistroColaborador } from "./application/registrar-colaborador";
import { crearSubidaDocumento } from "./application/subir-documento";
import { chatWebSocket } from "./infrastructure/chat-websocket";
import { colaboradoresHttp } from "./infrastructure/colaboradores-http";
import { documentosHttp } from "./infrastructure/documentos-http";

export const registrarColaborador = crearRegistroColaborador(colaboradoresHttp);
export const subirDocumento = crearSubidaDocumento(documentosHttp);
export const conectarChat = crearConexionChat(chatWebSocket);
