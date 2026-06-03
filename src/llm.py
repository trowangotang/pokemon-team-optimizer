import ollama

def analyze_team_with_claude(team_text, format_name):
    response = ollama.chat(
        model="llama3.2",
        messages=[
            {
                "role": "system",
                "content": "Du er en erfaren norsk Pokémon competitive battling-analytiker."
            },
            {
                "role": "user",
                "content": f"Analyser dette Pokémon-laget for {format_name}:\n\n{team_text}"
            }
        ]
    )

    return response["message"]["content"]