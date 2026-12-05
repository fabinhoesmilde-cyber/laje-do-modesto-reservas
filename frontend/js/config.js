// Configuração única do site. Carregue este arquivo antes de qualquer
// outro script que fale com a API.
//
// Endereço da API: para publicar o site, troque só o valor abaixo, ou
// defina window.LAJE_API_URL antes deste arquivo.
const API_URL = (window.LAJE_API_URL || "http://127.0.0.1:8000/api").replace(/\/+$/, "");
