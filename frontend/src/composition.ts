import { crearConexionChat } from "./application/conectar-chat";
import { crearSubidaDocumento } from "./application/subir-documento";
import { chatWebSocket } from "./infrastructure/chat-websocket";
import { documentosHttp } from "./infrastructure/documentos-http";

export const subirDocumento = crearSubidaDocumento(documentosHttp);
export const conectarChat = crearConexionChat(chatWebSocket);
