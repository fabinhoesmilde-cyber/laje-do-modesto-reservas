// Configuração única do site. Carregue este arquivo antes de qualquer
// outro script que fale com a API.
//
// Endereço da API: dá para forçar um definindo window.LAJE_API_URL antes
// deste arquivo.
//
// Sem isso: no computador (Live Server em 127.0.0.1/localhost) usa a API
// local; publicado, usa /api no mesmo domínio do site (Nginx, ver docs/09).
const API_URL_PADRAO = ["127.0.0.1", "localhost"].includes(location.hostname)
    ? "http://127.0.0.1:8000/api"
    : "/api";
const API_URL = (window.LAJE_API_URL || API_URL_PADRAO).replace(/\/+$/, "");
