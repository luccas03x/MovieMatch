/*
 * Configuração da versão web.
 *
 * TMDB_KEY: chave da API do TMDB (v3, "API Key"). Crie a sua de graça em
 * https://www.themoviedb.org/settings/api. Ela fica visível para quem abrir o
 * site, mas só dá acesso de leitura a dados públicos de filmes. Se ficar vazia,
 * o site pede para cada visitante colar a própria chave.
 *
 * A chave da Groq (IA) NUNCA deve ser colocada aqui: quem quiser usar a IA cola
 * a própria chave no site, e ela fica guardada só no navegador dessa pessoa.
 */
window.MM_CONFIG = {
  TMDB_KEY: "9a4a305acbfb1c383ca2dcf885295fb1",
  MODELO_IA: "openai/gpt-oss-20b",
  REPOSITORIO: "https://github.com/luccas03x/MovieMatch",
};
