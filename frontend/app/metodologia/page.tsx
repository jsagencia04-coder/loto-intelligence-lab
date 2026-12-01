import type { Metadata } from "next";
import { ProsePage } from "@/components/Prose";

export const metadata: Metadata = {
  title: "Metodologia",
  description: "Fórmulas, testes estatísticos, simulação e auditoria usados no LOTO INTELLIGENCE LAB.",
  alternates: { canonical: "/metodologia" },
};

export default function Page() {
  return (
    <ProsePage title="Metodologia" intro="Como cada número do laboratório é produzido, e o que ele não significa.">
      <h2>1. Dados</h2>
      <p>Os resultados de todas as modalidades (Lotofácil, Mega-Sena, Quina, Dupla Sena, Lotomania, Timemania e Dia de Sorte) são importados automaticamente, a cada 30 minutos e a cada 10 minutos nos horários de sorteio, de uma fonte independente (não oficial) que reproduz os resultados divulgados pela CAIXA. Cada concurso é validado: quantidade correta de dezenas distintas, todas dentro do universo da modalidade, data não futura. Na Lotomania a dezena &quot;00&quot; é tratada como 100; na Dupla Sena as estatísticas usam o 1º sorteio e a conferência de jogos considera os dois. Concursos repetidos são ignorados; divergências entre fontes são registradas como revisões pendentes e nunca sobrescrevem o dado existente sem aprovação.</p>

      <h2>2. Probabilidade exata</h2>
      <p>Em uma modalidade com N dezenas e D sorteadas, o número de acertos de uma aposta com n dezenas segue a distribuição hipergeométrica (na Lotofácil, N = 25 e D = 15, com <code>C(25,15) = 3.268.760</code> combinações):</p>
      <p><code>P(X = k) = C(D,k) · C(N − D, n − k) / C(N, n)</code></p>
      <p>Os cálculos usam aritmética racional (frações exatas). Na Lotofácil e no Dia de Sorte, carteiras com várias apostas são avaliadas enumerando todos os resultados possíveis. Nas demais modalidades (Mega-Sena tem mais de 50 milhões de resultados), a enumeração é inviável e a carteira é avaliada pelo simulador Monte Carlo, com intervalo de confiança.</p>

      <h2>3. Estatística descritiva e inferência</h2>
      <ul>
        <li><strong>Frequência por dezena:</strong> teste binomial exato com <code>p = D/N</code>, intervalo de Wilson e correção de Benjamini–Hochberg para os N testes.</li>
        <li><strong>Uniformidade:</strong> qui-quadrado corrigido para sorteio sem reposição. Como as N indicadoras de um sorteio somam sempre D, a estatística clássica segue <code>c · χ²(N − 1)</code> com <code>c = (1 − p)·N/(N − 1)</code> (≈ 0,4167 na Lotofácil). Dividimos por c. A calibração (≈ 5% de rejeição sob H0) é verificada em teste automatizado.</li>
        <li><strong>Independência entre concursos:</strong> repetições do concurso anterior comparadas à hipergeométrica exata (média esperada D²/N; 9 na Lotofácil).</li>
        <li><strong>Aleatoriedade da ordem:</strong> teste de sequências de Wald–Wolfowitz por dezena.</li>
        <li><strong>Características</strong> (pares/ímpares, primos, soma, sequências, faixas): distribuição observada vs. distribuição teórica exata (enumeração completa ou fórmulas combinatórias exatas, conforme a modalidade); qui-quadrado com agrupamento de caudas e tamanho de efeito w de Cohen.</li>
        <li><strong>Estabilidade temporal:</strong> contingência entre blocos com valor-p calibrado por simulação Monte Carlo.</li>
        <li><strong>Pares e trincas:</strong> testes binomiais com correção para todos os pares e trincas possíveis da modalidade.</li>
      </ul>

      <h2>4. Laboratório de hipóteses</h2>
      <p>A amostra é dividida em treino e teste em ordem cronológica. O teste roda no treino, com correção de Bonferroni pelo tamanho da família de hipóteses declarada. Em seguida, é repetido na amostra posterior e comparado com sorteios uniformes simulados (taxa de falso positivo e valor-p empírico do efeito). Classificações:</p>
      <ul>
        <li><strong>Sem evidência estatística suficiente:</strong> não significativo no treino após correção.</li>
        <li><strong>Evidência exploratória:</strong> significativo no treino, mas não reproduzido no teste.</li>
        <li><strong>Resultado inconclusivo:</strong> amostra insuficiente ou tendência sem significância no teste.</li>
        <li><strong>Resultado confirmado em amostra independente:</strong> significativo no treino e reproduzido no teste, na mesma direção.</li>
      </ul>
      <p>Mesmo um resultado confirmado não implica vantagem financeira.</p>

      <h2>5. Geração de combinações</h2>
      <p>O modo aleatório sorteia uniformemente entre todas as combinações. O modo configurável sorteia uniformemente dentro do subconjunto que satisfaz os filtros (por enumeração na Lotofácil e no Dia de Sorte; por amostragem com rejeição nas demais). O modo otimizado usa o solver CP-SAT do Google OR-Tools para minimizar a maior sobreposição entre jogos, com equilíbrio opcional do uso das dezenas. Nenhum modo altera a probabilidade de uma aposta simples (na Lotofácil, 1 em 3.268.760).</p>

      <h2>6. Monte Carlo e backtesting</h2>
      <p>O simulador gera sorteios uniformes, marca os resultados como simulados e mostra o cálculo exato ao lado quando disponível. O backtesting walk-forward entrega à estratégia apenas os concursos anteriores a cada data, com seed determinística, e compara com carteiras aleatórias de mesmo tamanho. A significância é obtida por um teste de aleatorização condicional: as carteiras geradas são mantidas e milhares de históricos de sorteios uniformes são reamostrados. Testes de postos (Wilcoxon) e o teste t produziam falsos positivos acima de 5%, porque os prêmios de carteiras correlacionadas têm caudas pesadas; a taxa do teste adotado foi medida em 6,5% em 200 execuções simuladas.</p>

      <h2>7. Auditoria</h2>
      <p>Cada estratégia registrada recebe um hash <code>SHA-256</code> do seu conteúdo canônico mais o hash do registro anterior, formando uma cadeia. O banco recusa alterações e exclusões por gatilho. Depois do sorteio de referência, o resultado é gravado em outra cadeia append-only. Qualquer pessoa pode verificar a integridade em <code>/api/audit/verify</code>.</p>

      <h2>8. Inteligência artificial</h2>
      <p>O LOTO AI ANALYST recebe apenas ferramentas do backend. Os números que ele apresenta vêm dessas ferramentas; o modelo é instruído a não estimar probabilidades, não apresentar previsões e indicar limitações. Sem chave configurada, o assistente fica indisponível. Ele nunca é simulado.</p>
    </ProsePage>
  );
}
