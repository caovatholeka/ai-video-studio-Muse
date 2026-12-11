# -*- coding: utf-8 -*-
import json
import math
import os

SCRIPT_PATH = "projects/a_day_in_vietnam_1000_years_ago/script.json"
META_PATH = "projects/a_day_in_vietnam_1000_years_ago/audio/audio_metadata.json"

ADDITIONAL_SHOTS = {
    "scene_01": [
        {
            "img": "scene_01_shot_3.mp4",
            "prompt": "Cinematic medium tracking shot moving along the riverbank as silhouette of early fishermen in traditional hemp giao-linh tunics gently untie a small wooden sampan under ancient banyan trees, misty dawn atmosphere, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), authentic ancient Vietnamese wooden architecture with curved terracotta yin-yang roofs and Ly-style lotus-dragon carvings, traditional giao-linh and vien-linh hemp and silk robes, natural misty morning lighting, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_02": [
        {
            "img": "scene_02_shot_3.mp4",
            "prompt": "Ground-level cinematic dolly shot looking past the opening gates as early morning merchants and peasants carrying bamboo shoulder poles step into Thang Long citadel courtyard, morning torchlight casting long shadows on damp cobblestones, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), authentic ancient Vietnamese wooden architecture, traditional giao-linh hemp robes, natural dawn lighting, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_03": [
        {
            "img": "scene_03_shot_3.mp4",
            "prompt": "Cinematic exterior panning shot following thin morning smoke rising from the thatch roof into lush green banana and betel palm groves, a rooster crowing on a bamboo fence in misty golden sunrise, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), authentic ancient Vietnamese village life, traditional hemp garments, natural morning light, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_04": [
        {
            "img": "scene_04_shot_3.mp4",
            "prompt": "Cinematic close-up of a veteran warrior inspecting his dark dragon chest tattoos in a polished bronze mirror by the window as morning sunlight streams through wooden slats, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), authentic ancient Vietnamese culture, natural window lighting, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_05": [
        {
            "img": "scene_05_shot_3.mp4",
            "prompt": "Cinematic medium shot of high ministers bowing respectfully with jade tablets held in two hands, fragrant incense smoke drifting through carved wooden dragon pillars illuminated by golden morning light, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), imperial court ceremony, authentic Ly Dynasty silk robes and wooden palace architecture, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_06": [
        {
            "img": "scene_06_shot_3.mp4",
            "prompt": "Cinematic side tracking shot of Vietnamese farmers in indigo hemp clothes singing folk chants while transplanting young green rice seedlings in sparkling morning water, reflections of fluffy clouds in the flooded paddy, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), authentic agricultural life, natural sunlight, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_07": [
        {
            "img": "scene_07_shot_3.mp4",
            "prompt": "Cinematic push-in shot showcasing wooden cargo boats gliding across To Lich river towards bustling docks flanked by bamboo sheds and trade stalls, morning mist catching bright sunbeams, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), river merchant harbor, authentic wooden boats and market life, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_08": [
        {
            "img": "scene_08_shot_3.mp4",
            "prompt": "Atmospheric tracking shot gliding through narrow market canopy aisles filled with clay pottery, colorful woven textiles, and steaming street-side clay stoves, lively crowd in earth-tone giao-linh robes, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), authentic ancient marketplace, natural dappled morning light, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_09": [
        {
            "img": "scene_09_shot_3.mp4",
            "prompt": "Cinematic medium shot of an artisan inspecting a freshly fired glossy jade-green celadon vase reflecting warm light from the kiln mouth, delicate crackle glaze and lotus relief, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), authentic ancient craft workshop, dramatic kiln fire glow, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_10": [
        {
            "img": "scene_10_shot_3.mp4",
            "prompt": "Cinematic slow pan across rows of freshly dyed golden and crimson silk bolts hanging in the open-air courtyard billowing gently in the West Lake breeze, sunlit water glistening in background, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), traditional silk workshop, natural sunlight, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_12": [
        {
            "img": "scene_12_shot_3.mp4",
            "prompt": "Cinematic close-up of the elderly monk physician carefully wrapping measured herbal remedies into dried lotus leaves tied with thin hemp cord for a grateful villager, warm sunlight across wooden medicine cabinets, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), traditional medicine pagoda, natural ambient lighting, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_13": [
        {
            "img": "scene_13_shot_3.mp4",
            "prompt": "Heartwarming cinematic medium shot of parents laughing and handing a fragrant grilled fish wrapped in banana leaf to their young child on the shaded veranda, gentle breeze swaying nearby bamboo, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), authentic family meal, natural soft daylight, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_14": [
        {
            "img": "scene_14_shot_2.mp4",
            "prompt": "Cinematic medium shot of court musicians in silk vien-linh tunics playing classical stone chimes and bronze bells softly in the background of the imperial dining pavilion, golden sunlight filtering through silk screens, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), royal banquet atmosphere, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        },
        {
            "img": "scene_14_shot_3.mp4",
            "prompt": "Close-up cinematic tracking shot over exquisite porcelain plates of roasted delicacies garnished with edible flowers and steamed lotus-seed rice inside carved lacquer boxes, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), imperial culinary artistry, soft luxury lighting, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_15": [
        {
            "img": "scene_15_shot_2.mp4",
            "prompt": "Cinematic slow tracking shot showing peaceful wooden veranda of thatched home, clay water jug in shade, woven conical hat resting on a bamboo bench, distant heat shimmer over fields, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), tranquil rural life, natural midday lighting, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_16": [
        {
            "img": "scene_16_shot_3.mp4",
            "prompt": "Cinematic tracking shot along row of attentive barefoot students sitting cross-legged behind low wooden desks, stacks of bound sutras and grinding ink on dark slate inkstones, golden afternoon sun, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), ancient temple school, natural warm lighting, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_17": [
        {
            "img": "scene_17_shot_2.mp4",
            "prompt": "Cinematic slow-motion shot peeling back a crisp sheet of handmade do paper from the inked wooden block, revealing crisp black calligraphy and lotus border engravings, soft window dust motes, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), ancient woodblock printing, natural side lighting, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_18": [
        {
            "img": "scene_18_shot_3.mp4",
            "prompt": "Cinematic action shot of two elite guards in scale armor sparring with iron curved swords and rattan shields in rhythmic martial arts combat, dust kicking up in golden afternoon light, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), elite military training, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_19": [
        {
            "img": "scene_19_shot_3.mp4",
            "prompt": "Epic wide cinematic crane shot showing flotilla of wooden war boats with dragon flags fluttering and war elephants lined up on the bank, river current glistening in afternoon sun, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), imperial naval and elephant corps, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_20": [
        {
            "img": "scene_20_shot_2.mp4",
            "prompt": "Cinematic medium tracking shot of the soldier-farmer sharpening a bronze sickle against a river stone while laughing with fellow villagers, sturdy physique visible beneath coarse hemp work tunic, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), Ngu Binh U Nong policy, golden afternoon light, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        },
        {
            "img": "scene_20_shot_3.mp4",
            "prompt": "Wide atmospheric landscape shot of village fields where farmers work side by side, a bronze gong hanging from a wooden watchtower ready to summon defenders, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), peaceful defense readiness, authentic rural Dai Viet, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_21": [
        {
            "img": "scene_21_shot_2.mp4",
            "prompt": "Cinematic medium shot of village elders and master builders using wooden levels and hemp ropes to inspect the slope of the earthen dike, Red River currents surging powerfully in background, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), historic dike engineering, late afternoon sunlight, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_23": [
        {
            "img": "scene_23_shot_2.mp4",
            "prompt": "Cinematic medium tracking shot of village women in brown hemp skirts combing their glossy long black hair with carved wooden combs by the water's edge as dusk settles over river lilies, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), ancient hygiene tradition, soft dusk twilight, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_24": [
        {
            "img": "scene_24_shot_2.mp4",
            "prompt": "Cinematic street view through Thang Long residential lane at nightfall, oil lamps glowing behind wooden lattice windows, quiet earthen pathway bathed in warm amber lamp light, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), nocturnal city atmosphere, warm candlelight glow, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_25": [
        {
            "img": "scene_25_shot_2.mp4",
            "prompt": "Cinematic close-up of grandfather's weathered hands tracing ancient dong son spiral patterns in the hearth ashes as sparks rise toward the thatched ceiling, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), storytelling tradition, warm flickering firelight, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        },
        {
            "img": "scene_25_shot_3.mp4",
            "prompt": "Wide cozy shot of the whole family huddled together on rush mats near the wood fire, steam rising from boiled sweet potatoes, shadows dancing on woven bamboo walls, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), family bonding, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_26": [
        {
            "img": "scene_26_shot_3.mp4",
            "prompt": "Cinematic peek behind the bamboo screen showing skilled puppeteers waist-deep in water deftly manipulating long bamboo rods and strings, smiles on their faces, torchlight reflections, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), traditional water puppetry craft, dramatic night lighting, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_27": [
        {
            "img": "scene_27_shot_2.mp4",
            "prompt": "Cinematic tracking shot over village thatched roofs bathed in glowing full moonlight, silhouettes of musicians on a wooden veranda, river water shimmering beneath silver moonbeams, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), nocturnal folk music, ethereal moonlit atmosphere, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_28": [
        {
            "img": "scene_28_shot_2.mp4",
            "prompt": "Cinematic low-angle shot of imperial guards pausing beneath a wooden gateway to inspect a sealed bronze royal pass held by an imperial courier, lantern light catching metal rivets, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), night security and law enforcement, dramatic shadows, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_29": [
        {
            "img": "scene_29_shot_2.mp4",
            "prompt": "Cinematic slow pull-back revealing rows of cedarwood book cabinets filled with rolled scrolls and bamboo slips, warm oil lamps glowing against dark wooden beams, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), national archives, scholarly atmosphere, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_30": [
        {
            "img": "scene_30_shot_2.mp4",
            "prompt": "Cinematic slow dolly shot through pagoda wooden veranda looking out at tranquil Zen rock and lotus garden illuminated by soft moonbeams, absolute silence, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), Buddhist meditation, peaceful nocturnal ambiance, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_31": [
        {
            "img": "scene_31_shot_2.mp4",
            "prompt": "Cinematic wide shot showing silhouette of an ancient pagoda tower with curved dragon eaves outlined against the glowing violet and cyan arch of the Milky Way, gentle river breeze, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), pristine ancient night sky, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_32": [
        {
            "img": "scene_32_shot_2.mp4",
            "prompt": "Cinematic medium shot of village men reinforcing wooden bamboo watergates against surging muddy floodwaters with determined expressions, lightning flashes illuminating the dark sky, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), resilience against nature, dramatic stormy lighting, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        },
        {
            "img": "scene_32_shot_3.mp4",
            "prompt": "Heartfelt cinematic shot of neighbors rebuilding a storm-damaged thatched roof together under breaking morning clouds, golden sunbeams piercing through storm mist, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), communal solidarity, hopeful lighting, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_33": [
        {
            "img": "scene_33_shot_2.mp4",
            "prompt": "Cinematic visual transition merging ancient Ly Dynasty wooden architecture silhouettes with modern Hanoi skyline at twilight, Red River flowing steadily between past and present, Historical epic live-action cinema set in Dai Viet and modern Vietnam, seamless temporal continuity, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        },
        {
            "img": "scene_33_shot_3.mp4",
            "prompt": "Close-up cinematic shot of warm hands holding a freshly harvested bundle of golden rice stalks against the setting sun, symbolizing a thousand years of continuous heritage, Historical epic cinema, golden hour lighting, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ],
    "scene_34": [
        {
            "img": "scene_34_shot_2.mp4",
            "prompt": "Cinematic wide tracking shot over Thang Long citadel roofs and tranquil river as golden morning sun fully rises, birds soaring into the blue sky over Dai Viet, timeless peaceful dignity, Historical epic live-action cinema set in 11th-century Dai Viet (Ly Dynasty Vietnam, 1026 AD), inspiring sunrise lighting, 35mm anamorphic lens, photorealistic 8k --ar 16:9"
        }
    ]
}

def expand_shots():
    with open(META_PATH, "r", encoding="utf-8") as f:
        meta = json.load(f)

    with open(SCRIPT_PATH, "r", encoding="utf-8") as f:
        scenes = json.load(f)

    pause_s = 1.25
    total_shots = 0

    for sc in scenes:
        sid = sc["id"]
        audio_dur = meta["scenes"][sid]["duration"]
        total_dur = round(audio_dur + pause_s, 3)
        needed_n = math.ceil(total_dur / 10.0)

        current_shots = sc.setdefault("shots", [])
        if len(current_shots) < needed_n:
            if sid in ADDITIONAL_SHOTS:
                for add_shot in ADDITIONAL_SHOTS[sid]:
                    if len(current_shots) < needed_n:
                        current_shots.append(add_shot)

        # Đảm bảo visual_Queue đồng bộ 100% với shots
        sc["visual_Queue"] = [sh["img"] for sh in current_shots]
        total_shots += len(current_shots)
        print(f"[{sid}] Dur={total_dur:.2f}s -> {len(current_shots)}/{needed_n} shots (Queue: {len(sc['visual_Queue'])})")

    with open(SCRIPT_PATH, "w", encoding="utf-8") as f:
        json.dump(scenes, f, ensure_ascii=False, indent=2)

    print("=" * 60)
    print(f"✓ CẬP NHẬT HOÀN TẤT: Tổng cộng {total_shots} video clips MP4 cho 34 phân cảnh!")
    print("=" * 60)

if __name__ == "__main__":
    expand_shots()
