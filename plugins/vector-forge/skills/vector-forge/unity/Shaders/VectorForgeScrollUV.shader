// VectorForge UV-scroll shader for endless sky, cloud and fog layers: instead of moving or duplicating
// objects, the texture slides inside a Quad / SpriteRenderer. The texture must be imported with
// Wrap Mode U = Repeat (the importer does this for seamless background layers) and must NOT be packed
// in a Sprite Atlas. The offset is snapped to whole texels so the pixels stay crisp.
Shader "VectorForge/ScrollUV"
{
    Properties
    {
        [PerRendererData] _MainTex ("Texture", 2D) = "white" {}
        _Color ("Tint", Color) = (1, 1, 1, 1)
        _ScrollPx ("Scroll speed (texels/second, x y)", Vector) = (4, 0, 0, 0)
        _OffsetPx ("Extra offset (texels, set by script for parallax)", Vector) = (0, 0, 0, 0)
    }
    SubShader
    {
        Tags { "Queue" = "Transparent" "RenderType" = "Transparent" "IgnoreProjector" = "True" "PreviewType" = "Plane" }
        Cull Off
        ZWrite Off
        Lighting Off
        Blend SrcAlpha OneMinusSrcAlpha

        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"

            sampler2D _MainTex;
            float4 _MainTex_TexelSize;
            fixed4 _Color;
            float4 _ScrollPx;
            float4 _OffsetPx;

            struct appdata { float4 vertex : POSITION; float4 color : COLOR; float2 uv : TEXCOORD0; };
            struct v2f { float4 pos : SV_POSITION; fixed4 color : COLOR; float2 uv : TEXCOORD0; };

            v2f vert (appdata v)
            {
                v2f o;
                o.pos = UnityObjectToClipPos(v.vertex);
                float2 texels = floor(_Time.y * _ScrollPx.xy + _OffsetPx.xy); // whole texels only
                o.uv = v.uv + texels * _MainTex_TexelSize.xy;
                o.color = v.color * _Color;
                return o;
            }

            fixed4 frag (v2f i) : SV_Target
            {
                return tex2D(_MainTex, i.uv) * i.color;
            }
            ENDCG
        }
    }
}
