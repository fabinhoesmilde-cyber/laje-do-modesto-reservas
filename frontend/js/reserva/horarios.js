// ======================================
// HORÁRIOS
// ======================================

// Os horários vêm da configuração do painel ("Horários"):
// de hora_inicio_minima a hora_inicio_maxima, de hora em hora.
// app.js chama carregarHorarios() depois de ler a configuração.

function horaInteira(texto, padrao){

    const hora = parseInt(String(texto || "").split(":")[0], 10);

    return Number.isNaN(hora) ? padrao : hora;

}

function listaDeHorarios(configuracoes){

    const primeira = horaInteira(configuracoes && configuracoes.hora_inicio_minima, 8);
    const ultima = horaInteira(configuracoes && configuracoes.hora_inicio_maxima, 21);
    const lista = [];

    for(let hora = primeira; hora <= ultima; hora++){
        lista.push(`${String(hora).padStart(2, "0")}:00`);
    }

    return lista;

}

function carregarHorarios(configuracoes){

    const container =
        document.getElementById("horarios-container");

    if(!container){
        return;
    }

    container.replaceChildren();

    const horarios = listaDeHorarios(configuracoes);

    horarios.forEach(horario=>{

        const card =
            document.createElement("div");

        card.className="horario-card";

        card.textContent=horario;

        card.addEventListener("click",()=>{

            selecionarHorario(card,horario);

        });

        container.appendChild(card);

    });

}

function selecionarHorario(card,horario){

    document
        .querySelectorAll(".horario-card")
        .forEach(c=>{

            c.classList.remove("selected");

        });

    card.classList.add("selected");

    controller.selecionarHorario(horario);

}