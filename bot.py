import discord
from discord import app_commands
import aiohttp
import asyncio
import os
import io

DISCORD_TOKEN = os.environ["DISCORD_TOKEN"]
REPLICATE_API_TOKEN = os.environ["REPLICATE_API_TOKEN"]

intents = discord.Intents.default()
client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)

@tree.command(name="imagine", description="Generate an AI image from a prompt")
@app_commands.describe(prompt="Describe the image you want to generate")
async def imagine(interaction: discord.Interaction, prompt: str):
    await interaction.response.defer(thinking=True)
    try:
        async with aiohttp.ClientSession() as session:
            headers = {
                "Authorization": "Token " + REPLICATE_API_TOKEN,
                "Content-Type": "application/json"
            }
            payload = {
                "version": "7762fd07cf82c948538e41f63f77d685e02b063e37e496e96eefd46c929f9bdc",
                "input": {
                    "prompt": prompt,
                    "width": 1024,
                    "height": 1024,
                    "num_outputs": 1,
                    "scheduler": "K_EULER",
                    "num_inference_steps": 30,
                    "guidance_scale": 7.5
                }
            }
            async with session.post("https://api.replicate.com/v1/predictions", json=payload, headers=headers) as resp:
                prediction = await resp.json()
                prediction_id = prediction["id"]
            image_url = None
            for _ in range(60):
                await asyncio.sleep(1)
                async with session.get("https://api.replicate.com/v1/predictions/" + prediction_id, headers=headers) as resp:
                    result = await resp.json()
                    if result["status"] == "succeeded":
                        image_url = result["output"][0]
                        break
                    elif result["status"] == "failed":
                        await interaction.followup.send("Image generation failed. Please try again.")
                        return
            if not image_url:
                await interaction.followup.send("Timed out. Please try again.")
                return
            async with session.get(image_url) as img_resp:
                img_data = await img_resp.read()
            file = discord.File(io.BytesIO(img_data), filename="generated.png")
            embed = discord.Embed(title="AI Generated Image", description="Prompt: " + prompt, color=0x7289da)
            embed.set_image(url="attachment://generated.png")
            embed.set_footer(text="Requested by " + interaction.user.display_name)
            await interaction.followup.send(embed=embed, file=file)
    except Exception as e:
        await interaction.followup.send("Something went wrong: " + str(e))

@client.event
async def on_ready():
    await tree.sync()
    print("Logged in as " + str(client.user))

client.run(DISCORD_TOKEN)
