#version 330 core

// Define que o atributo de entrada na posição 0 contém as coordenadas 3D do vértice.
layout (location = 0) in vec3 posicao;

// Matriz que transforma o objeto do seu espaço local para o espaço do mundo.
uniform mat4 modelo;
uniform mat4 visualizacao;
uniform mat4 projecao;

// Envia a posição do vértice no mundo ao fragment shader para cálculos de iluminação.
out vec3 posicaoMundo;

// Ponto de entrada do vertex shader, executado para cada vértice enviado à GPU.
void main()
{
    // Aplica a matriz de modelo à posição do vértice, incluindo coordenada homogênea w=1.
    vec4 mundo = modelo * vec4(posicao, 1.0);
    posicaoMundo = mundo.xyz;
    // Aplica visão e projeção para obter a posição final do vértice no espaço de recorte.
    gl_Position = projecao * visualizacao * mundo;
}
