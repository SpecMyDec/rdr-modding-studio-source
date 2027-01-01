"""The Zombies shield: the shield, its bench and its three parts as .xmod models, put into SWAT.DAT by the Xbox build when the
shield is on; drawn by the game's own code. The shield and its parts are the game's own Pig Josh body shield, taken from the
user's own files at the build (game_files); below, hand made: the bench, its textures and a plain shield as the fallback."""
import base64
import zlib

_FILES = {
    "sv_shield.xmod": (
        "eNq1mltwVdUdxnOSQzwBgtzCNUBIAgEChCQQIDl7n3AJARLuVwUF5CIIcr8o1ygXFQSDNwhYQZFLEVTU2pfsnWo7ttPGsT606IwP7YM606ljR8fW"
        "OmOn+/+t/1p84LQvDmfmsH7Z51trfetbe53/Po7bV27esmbD+sq8suGlZWnX0tLS/Ogdi96LtJVXRvQek56Wlhsz1+S9ILMm/KC1NfzlzmOBsi98"
        "YGU9OJ433HIo/OZL58Dvrj9p2Rfu/fUZ8I5PPrQcCjfV7vWun/tHOH7pymZl/xZOkkY4uIX9W7iZNM3RXL6dSxkeIm++9aYMz9FafLsWZawxWrtv"
        "166MTCoWHwhONX0SHkz9ulnZF176hyPgqt82VCmHwu/9c0Io/MWc2mZlX3hYqhr8ytGCQDlU9m9haKK+vu2rjDGjuTw7lzI8RN48600Znj9orfdn"
        "Hu3ulyaGBsIXTk+8iZu3PuM0yiEzaULqG94yZmg5un4T2/FFQ+OENNdNbMe3Y75dOSWc9M4WP+vdIeDwzCnw4L/Vg9+++nmzsGiE3+xwETz+o92B"
        "sGiEv6s4D071PQUWjfCHdQcD4T4Lj1UJi0Z4RcYT4GvTn0sKi0Z4XmfjZ9ahy5XCohE+UlELPpw3vVlYNMIHrx304Ce6h4Xh5yb+LHlDAw6YSRNQ"
        "38COGc3l27mErYfIm2+9CVvP0Vo8uxZhu8Zo7Z5du7DNJMrKt1kJ2wyjbH2brbDNPNoL3+6FsN2jaO98u3fCt+xpaDm6Htr9Fbb7Kxq7v8J2f0Vj"
        "91fY7q9o7P4K2/0Vjd1fYbu/orH7K2z3VzR2f4Xt/orG7i/86J7Cz038WfKGxu1jSHt9C68kjdlfO5fudWj313rTvQ7t/tq16F6Hdn/t2nWvQ7u/"
        "Nivd69Dur81W9zq0+2v3Qvc6tPtr9073Guy1ve5J7Wl7/Vzy2ndXvX/9frcn/M3r573q9zZ6zVu7eNF3LTTCh7ZM88bV5ESaAu+db/Zo3wJvW98c"
        "78rVj5ODFz/l/X3WGFwX1tKW9uJXF70BX8S9L/e3YvzSgT8kv3r/PYw//5sXkvMObcKY//nT8uS39SWe9I30AembSd9M+marj/wH5D+w/iPPgfUc"
        "+Qysz+hCYNcerTGwa4zWFdh1RWsJ7Fp0/IDGD2j8gMZvJv8B+Q/If0D+A9V7pE+SPkn6pNXrfgW0XwHtUUD7Aj/zV+5IRUtp6Hd2vx9xi6wr4tDs"
        "UAM+M++Gmz6TftJHuUW1+jLam183f67zYjya16cxUzRXS/r1PfDyfhj3I4Y+4lDewvK5fKZs9dCQ3idNivq2HF+2JvXdpRP+vz897ufW/Nmr89p5"
        "EzbvTZ2YMz/Vr/aIP+OLr/2nt+/3p3162Vu+d3vqo2TH1PlDk1Ki/2HdAS+35h3oE9vjqeJZFSnRL9mX7//i0hJf9DLPiBXboBf+S91foReuWLQM"
        "euFjlYd9Hb+Fxg9o/BYaP7TjR/5byH9A/lvIf2j9qz4kfUD6kPQB+WkhPwH5aSE/oa63IVpvi663IVpvoOttiNbbouttiNYbUp4tlGdAebZQnqH6"
        "T5F/j/ynyL9v/Zv7j983XtFZSRWdfcKzrVyTdue6OuyJtIuPnwRLKzrhzvt/Bb20cl1aub6r62u4Lq1cl1auD6nsjLG/nfqJ9/2Xaz3bynVpr34/"
        "FDpp/zjxY8+2tl/U4nvn+f4doLetXJd29Vu90F9a6Wdb229D5/3R898Vz7ZyTdqD19qgn7QXTv/Gt63NJwrGl+dB28ozt1yXVv6Ovhvxt7Tyd/T9"
        "iL+llb+t1vRvdW+jb/WNzox5qqlnSnTSyjVpRSet6KQ149Wn1E9KfaR0/pTOm7LfO6KT1szRkDJ+G1LGp7kXTjU16bxNOm+Tztuk8zZBV17+FnTS"
        "ik5a0UkrOml1veqvVf21qr9W9dcK3apVn0MnreikFZ20opNWt6HarCOtWrOq1tyrNe9qvqe3bF+yY8OGFXNq86Ifj2mFaTd+Pf74JPzvkyF/60h5"
        "NGqZDjvipw9bZsdds3nD+mjYRPTX737asDISRh2T1sH9jravGP2bTv9m0L9xfG64DdhoMsnVHTRypn5u9Omubzo4rjOm49Mbv+rbKGU4TRycoeNn"
        "uDHj+rnRxzGjGT8OpZk37rxlYmy70jZOY+bM1PHbuDETek1eWeCE+V4EZ4HbgY2n9hjPcDbYaDqATd873Zxy/UY+2ZRPW8oni/JJUD7tKJ/2lM+d"
        "lE97ndPoE26NbcFtdd6E89YBfhM6b5bTJMCZOn6WG7Ojfi6vTmCTbWewWVsXsPHUNXJhOQdsNN3Apm93sN6T8Vh6WkYs3iYzfkcsntU20S4Wz+7Q"
        "/s5YvFPnjl1i8ZxuXbvH4j179egdi/fpm9svFu+fn1cQiw8YWFgUiw8eMqg4Fh82fGhJLF5aNqI8Fh9VMXJ0ZNrcxt0o/BwKvzOF34nC70jhd6Hw"
        "u1L43Sn8rlH89tUFnKnjt3c3Xg44piFkO+4EvkPnzXZ9u4P/fzjudPeIWvvqCTbJ9gIbc73BxnRutLeW+4CNpi/Y9O0HTtPrNwLsQwH2ogB7UoA9"
        "KMDeFGAuBdiPAsyNlm5fvcGZOn5H3Ldm3o7OW98oNss9wdk6byfXtx/YvPKirbCv/mDTNx9s1l4ANp4Ko220PABsNAPBpm8ROE2v38hnAOWTT/n0"
        "p3zyKJ8CyqeQ8imifAqjW8y+CsCZOn5Xt/YB4HbqJ8dxf3C2zpvj+haBzWsQrpl7aDDY7P0QsNmbYrDJdChuWMPDwEYzHGz6loA73L7TPSj6uolh"
        "0nQ30TBwJzWfjjNoFpWOs2kWm+G4GNxZF5Xh+paAO+j1hONicBcdP4Gzb+ZN4IybELIcDwZ31XmzXN8SsBlzBILtBi4FdweXgXuAy8E9wSMRrOFR"
        "YKOpAJu+o8Hd9Hq641Hgnjp+Oo6YmTcdR8/4yXBcDu6l82a4vqPB3fR6wnE5uLeOn8DRNvMmcISNnyzHpeBcnTfL9R0N7vaTbx73DTmGnn/G6neI"
        "vCr1u0JeVXpG5JVEL8Me2Gh8sOmboucfn74BPHCejp+OM2jmTceZNc9lGY6rwP113gzXN0XfAEl6/qkC5+v4cXwnmHnj+pwrfto4Hgsu0HnbuL4p"
        "ev6ppgoyDmzWOB5s1j4BbLxNxCk3XAM2mklg07eWKsgkyqeG8hlP+YyjfKopnwmUz0TKp5bymUgVZAI4X8fv6NZeAy5UP50cjwMX6LydXN9aqiCT"
        "6flwCtiscSrYrL0ObLzV4wAangY2mulg03cGPR/elm9Ie/NPp/CnUfhTKfwpFP5kCr+Owq+n8GdQ+PX08FkHztfxEy7YaeBCDSHL8RRwgc6b5frO"
        "oIfPmVS+Z4FNgLPBJtg5YONtLr5lDc8DG818sOm7gMr3fMpnHuUzm/KZRfnMpHzmUD5zKZ8FlM9cKt9zwPk6fle39nngQvWT43gWuEDnzXF9F1D5"
        "XkgP53eBzRrvBpu1LwIbb4vxaGD4HrDR3As2fZfQw/m9lM89lM/dlM9dlM9CymcR5bOY8llC+dzWm38xPZwvAuer+fYu2HvAhbrYbMd3gQt0Udmu"
        "7xJ6OF9KlWUZVZb7qLIsp8qygirLSqosq6iy3E+VZRWFv5LCv4/CX0bhL6Xwl1P4Kyj8+yn8FVRZllNluY8qy0qqLKuosiyjyrKUKsv9VFlWU2VZ"
        "Q5XlAaosa6myrKPK8iBVlvVUWTZQZVlP+TxI+TxA+ayhfFZTPmspn3WUzwbKZx1VlrVUWR6gyvIgVZb1VFnWUGVZTZVlA1WW23rzb6SytYnK1mYq"
        "W1uobG2lsrWNytZ2Kls7qGxtp/C3UfibKfxNFP5GCn8Lhb+Vwt9B4W+lyrKFKstmqizbqLJsp8qyiSrLRqosO6iyPESV5WGqLDupsuyiyrKbKsse"
        "qix7qbLso8qyl/LZQ/nspHwepnweonx2UT67KZ99lM9uqiy7qLLspMqyhyrLXqosD1NleYgqyz6qLA1UWR6hyvIoVZb9VFkOUGU5SJXlEFWWx273"
        "f/axN/8hCv8ghf8ohf8Ihd9A4e+n8A9Q+I9R+AeosuynyvIoVZaDVFkOUWV5hCpLA1WWx6iyPI4fQAPAT4AHgg+Di8BHwIOUuzs+DDaaJ8GDwUfB"
        "Q5R7OH4SbDTHwMXgp8BDlXs6PgY2mkbwMOI09dzLeT4OHg5+GlyiPns5n4fx469INb2d5hnwCPXZ2/l8Ej8cB6sm12meBZeqz1zn8xh+dBarpo/T"
        "NILLiIep577O83PgcvDz4JHqs6/z+TRu9hLV9HOaE+BR6rOf83lbb/5ncMOOUAN5zsBJcIWGkOdCeBY3e6lq+jtNI3g0cZkGku8CaQKbn9inwGM1"
        "hHwXwvO42UeqpsBpToMr1WeB83kCB2WUagqd5gVwlfosdD5P4qBUqGaA0zSCk8Sj1fNA5/lnYPP/ZLwI9tXnQOfzFG7Msaopcpoz4JT6LHI+T+Mg"
        "VqpmkNOcBVerz0HO5wu4katUM9hpGsHjiJPqeYjz/BJ4PPhl8AT1OcT5fBE3vq+aYqc5B56oPoudzzM46CnVDHWaV8A16nOo83kWh6ZaNcOcphE8"
        "iXjc7b/5X8KpNYGcB9eCL4AnawjDXQgv49ROUE2J01wET9EQSlwI53CwJqpmhNNcAk/VEEa4EF7BwapRTanTNILriCep5zLn+efgevBl8DT1WeZ8"
        "XsBBnKyacqd5FTxdfZY7nxdxEKeoZqTTXAHPUJ8jnc9LOIhTVTPKaRrBM4nr1HOF83wVPAv8Gni2+qxwPi/jUE5TzWineR08R32Odj5fxcGdrpox"
        "TvMGeK76HON8XsHBnaGasU7TCJ5HPFM9VzrPj4Pna4WtxE9v47PS+XwNB3e2aqqc5ih4ofqscj5vy82fiB5lYpgo6SY6Cl6o5TuJn7QmhKQL4Q18"
        "i8xVjec0jeC7ief9yHzafwGTiOP6"),
    "sv_shield_table.xmod": (
        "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"),
    "sv_shield_p1.xmod": (
        "eNqllD9MFEEUxnduZ4+9v3B3HHeCf05FEUHUK5XdKwiRhFJLEhOjiSbGI6JIgJhLjBobiYUGo4WFWImNjQW3J4mVQSnUysSGaDSRxsbGRPd7826Y"
        "aCyME2bnN2++973Zx8LkqfMTZ6rnDpXKAwfLVtGyrHQ4RTgTvGJEwjkSzm6OYbYMTwxWs/bg1P1v/pe7Hzzw06GvAXjpQs4DQwNmTZ3jfhhf4jg0"
        "S+yD3Dr7+D/EnPfo3ovDq9/f+7PvXtbBD2++DsB3hhIeGBowNOL0MYq/nf/s/3ROBODZ9eUAjFwwNGBoPr1a9tcWuryrq9f88V2JANy58CYAR/qu"
        "E0MDhmamPEc8PLLo22PjpJntXwzAyAVDA4bm9rPLFfTOv7jihdxgrmMPRgx7Zmhr4U/F0qOGnNrjj9MUW6uOBiE3mH3swYhh39T2roySfmq9sxFy"
        "g7mCPRgx7KFX2tpvc2Nkrzyv9Dy44TVXxLBOn6V6FtaxW/PEWKEDz7Q/IT1WxLE2PScmj1+qVk8ePVLCV5Q0vqg/b/L3m2HPTiXDtcy2xf+3LZNv"
        "0Yrqv4LmEMYzYjxt4ynpXLFDrDRR41othnOUz5U+onMjxJIrRujU0nUcJltrJLHN/rb2lHyu9JIqKn9JSlVX6rtFybv5po7WqJpR9nc2eiJFxLKF"
        "dKKyRchY3E0ImUonW4XMZNtyQuY72gvWgfDXDUuXDTBixC5xnDhGnCBWL5Ck4opTxEqTJla5rfqCiLuaU8Q2+7u6UTFi9QIu+TlcN6Y1SWKb/WPa"
        "M2k0M2E0M04c57pS3y1N3i7XdbTGNZrZajSzjc8xMsQqN0us7pEjVndrp3/WivPEStNBrHILxBbHk5rzxDb7J/W7Z4gdvk9Kc45Yct2Uzi0QWxzf"
        "6E/O6E/W6E/e6E+H0Z+M0Z82oz+Ff/zYhNzUWewScsvWzduE3L6jtFPIXbu7e4Ts3bunT8h9A/37rV9WRQhp"),
    "sv_shield_p2.xmod": (
        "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"),
    "sv_shield_p3.xmod": (
        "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"
        "iYALitf/p5vT+AuA1Rqs"),
    "sv_wood.tex": (
        "eNrtVzmSHUUQzZfZVXicAIsIHJmSIQOMwcPDwZNB4IoL4MrUAXTer6rcq/+cgJiev0z171wql/eyXuiFfiSsv329++Pz4/1f/z0+fvry+Pm3T4+f"
        "Pvz5+PWfr49fXv5+/P7vtwe9XW/X2/W/vRYKCEEvElk35lrtF8mEPbAXdNk/UAkVCQiZ6xabvN0wZeshW7FpI3YZk+cQTxHXGovlDcKBm8V0C+H/"
        "YCw/0v6+LVT6IaHWNF/bK9NmNsb6Z8YKSNdiK/ti1P515br3i9UNcdf3p2ggTaWGRkKTfXHsRt9b2wzX3Y6ok2ZAwmIEAIxKYOgUCQVbOgMZzzC1"
        "1XhFnjIA4guc9lMe7ls4sncTFvM5SSdBh/z+GpwWcdgHKv7Hb9zEV8RH1FsUlWyL9q0Bd9/E8xwhg1lkNo/diHvDqzauS3yJFvJlse0GGeMjfitw"
        "l8h6e+WOKuBljrmFPHPEWZb7oWu7u+qTfcvUI44eIyZUkuOXZZmXn3K1+HmFWqRFtC2jcSrIduvSTLJ1uwVQpkowaQBWU0puKORd93ZfIwBc2t9L"
        "GfcgMWZsWdtiqYbLa8dCZKm4lvAyQ1HJ1bpoO96filc7MeH/cntJX2v3V5dH9rKhgjkburn2f+mLQt5dsw7VfEYC3KKEhmkhVUGoGrc/PEq7skbI"
        "Z0om9eYTuGGTPxt4ybNDp+UF1aYcWT7sK8L+0NocaD1XHayRgG77tv+sYHIYG2goQeHN8OKR5/iT17yvUp7uMKO5ecq/tWlFzOQd5cgXDiz3+kNv"
        "GqEDWAu5VzuIBxPP9Z+gKXeaMqCz3zgr+Og/g1nuAOGBnuqVo0sQA17pfyGupDVmtPZxbwxmnbg6/kB1qxWJiKtiObUxJU01/MvOG410fU5ASiC8"
        "4c2fKPx1gEP1lwSOHTTdOwKJ/yOrC4lPiB6mK4tyIMyxk7DxD+eY0vAttCUjWNVdNCnRQpKS+BhmNNBkg8aV/msNSCMFry2guoOQGwUi58GdXL8V"
        "oliWGr5nAwEdraWGEyRI0JFM37OhdSUn98/jJl/ZSLQJEpaTHA/k8cWgqvKQD+y+k+MkY5SEPwTBIYuZWjRxb47IPAV6jpxwYr4q6OEncrTGq/FO"
        "OpFS93+rGDjAofbWcdBrxlqU877ZfyJHnVZy/7P279tXVvEpVuerOzieHu825uqoBM6Uv4Nzm4jhxei521bHMW2HfJADWs3WfNabmrnNngqVBzn5"
        "sYFbd9R8KOZ/u0bIJzmKk3LIz4MqTvugV+w3GpOgGqpyHmjaNo2e5OicTi1IAzXXISdip9H7cFLyQDtDFOz27RuenfkXj7iXwlTMdOnrLs98H86S"
        "Ra2ExKneB3eT9+lkemUc5Lg+LHzsB70c6nLUkCxGH6Pv/eciSvz60KQ4NmZVTIcSeSbHKDYbKvNAJlHwOXi7Nx1/9KzGB0xz46Nz8I8JNfEPNUVS"
        "G8mW/+wet5EcOYY3cnRY5RjDkcRkqGLnQWSHQU/jABpkNWJyyqzzqxMzUl4kIBZ5ftUwfgctsR1H"),
    "sv_wood2.tex": (
        "eNrtVzuO1EAQ7XrVTjkAASJBIkAgbYLIdokIuAAh9z/EYNe/ur0XQGvYmWnb1fV/r/p5PI93g85/1/Xp++/H+88/Hl9e/jw+fH15PP36+/j47edj"
        "vF1v19v131/wDxo8xrx+wJ9N+SRbQH5yitGFITM2uZ7JS7Y6EBtx/YK8qBtzKpOnqtFUXpsxhaEYBxOnxSTPbHXo5hiLkV2eqHjO4eNpBKtOUVkM"
        "pbLbsJdgsrkZq0+nCmT8cP13ecgN5mtvmASPErqI+DHSRoDryrwxH8MWC5domdWsot8kNBpI/yE6ajWwy6PFTxJDxMXea+/UL+5vHhFRUcdtFfZH"
        "jpB/SB128xAHLEeu1SqUkYqpJrnUyPlFokrjB9MP2xa2Iio2S8Zn8eewJ1zaIPyXgtHLgi/yaBHpEm6/P9TokzmkbwK9Qvx26dB4SX5Ba+B0V0xA"
        "y5nZT2GxdFLGG276ItHt99u5mwaYLP5EiHRYxPUlQsWUVKKmXGISfgpcYE8TRae1kLWVaJYYUnR4WpKK4UiALEWXz6/8sNe4gEztXnpFXh2AJIeo"
        "oBJGQ6LhFbfJtzJjDUDvGdd7J39km6EUWVu1dDd51NxcElzsWe2nLf4TC+iPsQJTw+IrTDf5N5iZ1koJUxmaGYlp9ScUFBmvxCLgy8Wag7x9s/47"
        "MQGjAfPowOxVUvoPreQwX5ePd1r/G98qacQqVUaRXArZK6LiT6VyIJJ3hLw4xtXVwL+DswE52g5R0bVJ1BuHRNVeYYOCGqPbJoJmubFYcECJbepv"
        "3YoOkFnf2ZHU0z6dCpGTDXlHBSLsaN2bbYdEpA5K7oJxfbZ31Ij7heAuU8IV9cLthSBJe1iJO6mC3TR4f/KKT50cuVgTsApk5co8gRKaTo5CMeRe"
        "HjU0lJ+l8LM4ezBjw4MTED0aof+GHLEkQ8kCozZ3Nk4lx955GR5O/guI8dLayFECdazTls+HJ6rE3HmWewMnb6c27S2gSDGXOLg1cIRsTRH/nE9v"
        "wWkjx5xIl4m4T4tdvpMb1mmzEqEWhNOAnBV2cszSvpzwWCKAp/h/q5+YNhpDxg9lWr+Rn1vEo5sLcVBOops839Jo9azOXmv8F2TZZoKB6A3mnRxP"
        "BKBxr79nRvhuI0forU0/Rhvc6miw1j/tGrGdL3Vw4tZ/WsGoEtxnKj8a2qhCvf/JjlplpFJkyWGZDgseF6xL/JENqI/x3GbtEwrLbmeyK/7NdhxE"
        "gqf5wipfgH2i4u8U5iWq52/qQ3UaAzl4WDEgjwHavXCu58NPB9zkqRwcfMvpIPkPbUUTXg=="),
    "sv_iron.tex": (
        "eNrtV01qFUEQ7qrp6Uwn6kUUcSMBhUQ3igiiKIjgxgTMRl248gguXXndseu/+iUXENLiy3tT9VXXf9U8K8/KvQLjH523Hz7t7z9d7i9fv9sfv/y6"
        "f/5ytT94+Gh/+uLj/vvP3/3i6vv+/M3Ffnr2aj9/+2M/fXK23z+/3L/9/LWX23N7bs9/fbYKdds2KIitYYHx+2Tx0xBLAekUSN/p6G/6tg32MgRU"
        "Jg8GqBWWCY/G7N+AZfBn3fizFsVjqXCIR2KGWcTAqBSU76iHniW44jfncLzcT48n/GBYDvCqoJJZF1dIVFI8/yyY8Esy3tWTk56zQ9Eci83RHZSh"
        "3IhOMsOmCa52efSGpYY2e8fPWiuEns1tNy73sHhdrmGp47PyCXOa4zHBGR9RF78zXb0JppHjMa4vETWJ/RCAOMzrnT0WKRl4LAlvbqqBdz6hHR2t"
        "MhDV/hbx4c9Bdz/x9U0FMH49GmddRUCXpznrlU5lpkEgfHP8EZ8VwlIPGv9VOleb5YA6gDhWpa/JVSno4PTNqsYP37Cqfuu1MuesrE4XDxhW3MH4"
        "lclrUjlqhPBK51TxZPVMJAECxxRqiGgrvUb6uniY8F7ZpRgb3al0alMGCzaJ0ED3Li2J2Iqjt0r/iV43yMpJyoI3JXC8C5AfVUWClQlnkuNN54Hv"
        "0lMlTyRjR8hYJXCTZnwYQ9WgTbXCrKlrpDGTPmD45BLtitW6o6MsFTQFiQEsTUVSiig/oVvDOcpJ3syeMJukC1LP6u4O7RqYGCBUNXwFT9quBenV"
        "wX+LJZnfKh1X+1F61rVvjaedipMkdJS7UptNBlk/q6JUNzh6e2gZ73+iNOmHpQc5YHRdkFncpAm3Ega4m5NDJGEMzyMcog02fZArS6/vcvj6zaq6"
        "2zRCDPwNB7Frmxb1IRe0KGvtNU/cxLA4Hqam4ni5IDKzTt6HuN+mAnS+YcJbo5LGFV15PDyZ8TjVEsXG8NW6FuKdFr0NbM54M4gKY1GLCvCeh3iM"
        "waQCMBsuz1WXvoQFIt1TRvgGIxsdC4lcZYvKnIDm4gpTsLr30TDeFh0R0EM5vdb6qqZRinHsNNlHi5VJKvuqS2OXFJtrK9IhCcjKmbBR7IQHlxzD"
        "S5zi+Mi8VHnEiIyn+T9Nv2IVKcfosQa6yTH/E947K6ODnvHoi6XO51ymhge53ejR8iWkjJ/mv4c2gnB9PwjzScw0/3271u1wnETXDbJO8crz31Ot"
        "RBY43YrF4gUgjUvnc9rZkvghyeiHG/BoPZyISm+xKUMMu+L4FlNE3Fe3ezrTSDpt+4xvmIelbSj8gkQu0ZTnfXiLeUs9O71GpMbkyxhzdGmrqouP"
        "c8lE2/bnUkBPfZkLjQUwd1SWLHM3vG7xYsAG57nCQtqx7QMljdmcZzqW3YiW344G3ncdMzzWwpIyuAOnO8xvZ+PwklDyG05uExRHfZlBbW/59XAc"
        "mn0Ybo/ksp1FJ003Py+H+Lxk6Kip3sdtENokuIafmoZWjA40JTi+5o7mb4j5vRKPGy8uKfEKBL4a/u7kxHjHaneOtR1Wn2iCPzH1D/H/AJOPPLw="),
}


# ---------------------------------------------------------------- the shield out of the game's own Pig Josh body shield
# 2026-12-27, the user: "Make the shield use the pgj body shield model, for the parts, disassemble it and lay it out. Make
# a table the parts sit on once you built it." Made at the build from the user's own SWAT.DAT (pgj_bdy_shield + its
# picture pgj_shield, which the game has loaded); the bench above stays, and the hand-made shield is only the fallback.
GAME_MODEL = ("pgj_bdy_shield.xmod", "pgj_bdy_shield.mod")
GAME_TEXTURE = "pgj_shield"
TILT = 0.17346        # radians: Pig Josh carries it leaning, its face's normal is (0, .173, .985)
_EDGE_UV = ((0.895, 0.45), (0.935, 0.97))     # the picture's plain steel strip, on the cut edges


def _turn_x(a):
    import math
    import numpy as np
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], float)


def _game_shield(data):
    """The game's shield as [(points 3x3, normals 3x3, uvs 3x2)], upright, its middle at 0, the outside +z; its material."""
    import numpy as np
    from .modeladd import _lib
    builder, mod = _lib()[:2]
    tris, mats = builder.triangles_of(mod.read(data))
    if not tris:
        raise ValueError("no triangles in it")
    R = _turn_x(TILT)
    out = [(np.array([R @ np.array(c.position, float) for c in t.corners]), np.array([R @ np.array(c.normal, float) for c in t.corners]),
            np.array([c.uv1 for c in t.corners], float)) for t in tris]
    P = np.concatenate([p for p, _n, _u in out])
    mid = (P.min(0) + P.max(0)) / 2
    return [(p - mid, n, u) for p, n, u in out], mats[0]


def _cut(tris, normal, dist):
    """The part of a closed convex shape where normal . p <= dist, its cut closed with a flat steel edge."""
    import numpy as np
    normal = np.array(normal, float)
    normal, dist = normal / np.linalg.norm(normal), dist / np.linalg.norm(normal)
    out, rim, rim_uv = [], [], []
    for p, n, u in tris:
        d = p @ normal - dist
        poly = []
        for i in range(3):
            j = (i + 1) % 3
            if d[i] <= 0:
                poly.append((p[i], n[i], u[i]))
            if (d[i] <= 0) != (d[j] <= 0):
                k = d[i] / (d[i] - d[j])
                q = tuple(a[i] + (a[j] - a[i]) * k for a in (p, n, u))
                poly.append(q)
                rim.append(q[0])
                rim_uv.append(q[2])
        for i in range(1, len(poly) - 1):
            tri = tuple(np.array([poly[k][w] for k in (0, i, i + 1)]) for w in range(3))
            if np.linalg.norm(np.cross(tri[0][1] - tri[0][0], tri[0][2] - tri[0][0])) > 1e-9:
                out.append(tri)
    ring, ring_uv = [], []
    for q, w in zip(rim, rim_uv):
        if all(np.linalg.norm(q - r) > 1e-4 for r in ring):
            ring.append(q)
            ring_uv.append(w)
    if len(ring) >= 3:
        ring, ring_uv = np.array(ring), np.array(ring_uv)
        mid = ring.mean(0)
        a = np.cross(normal, (0, 0, 1.0))
        a /= np.linalg.norm(a)
        b = np.cross(normal, a)                       # (a, b, normal: right handed, so the ring goes round it outwards)
        order = np.argsort(np.arctan2((ring - mid) @ b, (ring - mid) @ a))
        ring, ring_uv = ring[order], ring_uv[order]
        A, Bb = (ring - mid) @ a, (ring - mid) @ b
        (u0, v0), (u1, v1) = _EDGE_UV
        uv = np.stack([u0 + (u1 - u0) * (Bb - Bb.min()) / max(1e-6, np.ptp(Bb)), v0 + (v1 - v0) * (A - A.min()) / max(1e-6, np.ptp(A))], 1)
        if ring_uv.shape[1] > 2:                      # (a model of the user's own: the colour at its own rim, one material)
            uv = ring_uv.copy()
            uv[:, 2] = ring_uv[0, 2]
        nn = np.array([normal] * 3)
        for i in range(1, len(ring) - 1):
            out.append((ring[[0, i, i + 1]], nn, uv[[0, i, i + 1]]))
    return out


def _placed(tris, R, at=(0, 0, 0)):
    import numpy as np
    return [((R @ p.T).T + np.array(at, float), (R @ n.T).T, u) for p, n, u in tris]


def _model(tris, material, rename=None):
    """material: one, or a list (a point's uv then has a third number: which). rename {picture: another}."""
    from .modeladd import _lib
    builder, mod = _lib()[:2]
    every = material if isinstance(material, (list, tuple)) else [material]
    which = [int(round(float(u[0][2]))) if len(u[0]) > 2 else 0 for _p, _n, u in tris]
    used = sorted(set(which))
    mats = [mod.Material(name=m.name, illum=m.illum, ambient=m.ambient, diffuse=m.diffuse, specular=m.specular,
                         textures=[(rename or {}).get(t, t) for t in m.textures], params=[], packets=[]) for m in (every[k] for k in used)]
    f = lambda a: tuple(float(v) for v in a)                    # noqa: E731
    return mod.write(builder.build([builder.Triangle(used.index(k), tuple(builder.Corner(f(p[i]), f(n[i]), uv1=f(u[i][:2])) for i in range(3)))
                                    for (p, n, u), k in zip(tris, which)], mats))


def _in_three(whole, mat):
    """{sv_shield_p1..p3.xmod}: a shield cut in three -- the top, the lower left, the lower right -- each lying flat on its
    back, its floor just above 0, its middle at 0. (The cuts are placed for a shield as wide and high as the built-in one:
    another's by its own size.)"""
    import math
    import numpy as np
    top = (0.16, -1.0, 0.0)                                      # slanted cuts: a broken shield, not a cake
    side = (1.0, 0.22, 0.0)
    neg = lambda v: tuple(-a for a in v)                        # noqa: E731
    P = np.concatenate([p for p, _n, _u in whole])
    kx, ky = (P.max(0) - P.min(0))[:2] / np.array(OWN_SIZE["shield"][:2])
    low = _cut(whole, neg(top), 0.06 * ky)
    pieces = [(_cut(whole, top, -0.06 * ky), 0.25), (_cut(low, side, 0.03 * kx), -0.35), (_cut(low, neg(side), -0.03 * kx), 0.5)]
    out = {}
    for i, (tris, a) in enumerate(pieces, 1):
        c, s = math.cos(a), math.sin(a)
        R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], float) @ _turn_x(-math.pi / 2)
        P = np.concatenate([p for p, _n, _u in _placed(tris, R)])
        lo, hi = P.min(0), P.max(0)
        out["sv_shield_p%d.xmod" % i] = _model(_placed(tris, R, (-(lo[0] + hi[0]) / 2, 0.01 - lo[1], -(lo[2] + hi[2]) / 2)), mat)
    return out


def game_files(data):
    """{sv_shield.xmod, sv_shield_p1..p3.xmod} out of pgj_bdy_shield's bytes: the whole shield, and it cut in three."""
    whole, mat = _game_shield(data)
    return dict({"sv_shield.xmod": _model(whole, mat)}, **_in_three(whole, mat))


# ---------------------------------------------------------------- the shield worn down
# 2026-12-28, the user: "options for "Damaged models" that shows the shield model being physically damaged when it's health
# gets to a specified increment": three of them, made here out of the shield there is (the game's or the user's own) -- dents
# and bullet holes, then a corner gone, then half its top -- or models of the user's own (shield_d1..d3)
def _finer(tris, most):
    """The same shape in triangles with no side over `most` (so that it can be dented)."""
    import numpy as np
    out, todo = [], list(tris)
    while todo and len(out) + len(todo) < 9000:
        p, n, u = todo.pop()
        L = [np.linalg.norm(p[(i + 1) % 3] - p[i]) for i in range(3)]
        i = int(np.argmax(L))
        if L[i] <= most:
            out.append((p, n, u))
            continue
        j, k = (i + 1) % 3, (i + 2) % 3
        mid = [(a[i] + a[j]) / 2 for a in (p, n, u)]
        for q in ((i, None, k), (None, j, k)):
            todo.append(tuple(np.array([mid[w] if x is None else a[x] for x in q]) for w, a in enumerate((p, n, u))))
    return out + todo


def _bitten(tris, planes):
    """A shape with a corner broken off: all but the part inside every plane (normal . p <= dist)."""
    out, rest = [], tris
    for n, d in planes:
        out += _cut(rest, tuple(-v for v in n), -d)
        rest = _cut(rest, n, d)
    return out


def damaged(whole, mat, stage, rename=None):
    """The shield's bytes at a stage of wear, 1 to 3."""
    import numpy as np
    P = np.concatenate([p for p, _n, _u in whole])
    hx, hy, hz = (P.max(0) - P.min(0)) / 2
    mid = (P.max(0) + P.min(0)) / 2
    def corner(sx, sy, *cuts):          # (each cut: the line through (x0, y0), (x1, y1), shares of the half size; the corner's side goes)
        pl = []
        for x0, y0, x1, y1 in cuts:
            a, b = np.array((sx * x0 * hx, sy * y0 * hy)), np.array((sx * x1 * hx, sy * y1 * hy))
            n = np.array((-(b - a)[1], (b - a)[0]))
            if n @ (np.array((sx * hx, sy * hy)) - a) > 0:
                n = -n
            n = n / np.linalg.norm(n)
            pl.append(((n[0], n[1], 0.0), float(n @ (a + mid[:2]))))
        return pl
    t = list(whole)
    if stage >= 2:
        t = _bitten(t, corner(1, 1, (.42, 1, .74, .52), (.60, .66, 1, .40)))
    if stage >= 3:
        t = _bitten(t, corner(-1, 1, (.10, 1, -.02 + .30, .38), (.18, .50, 1, .10)))
        t = _bitten(t, corner(1, -1, (.55, 1, .80, .62), (.62, .74, 1, .58)))
    t = _finer(t, 0.095)
    rng = np.random.default_rng(40 + stage)
    dents = [(rng.uniform(-.75, .75) * hx + mid[0], rng.uniform(-.8, .6) * hy + mid[1], rng.uniform(.08, .15), rng.uniform(.5, 1) * (.018, .032, .045)[stage - 1])
             for _ in range((4, 7, 10)[stage - 1])]
    bend = (0.0, 0.10, 0.28)[stage - 1]
    made = []
    for p, n, u in t:
        z, gx, gy = np.zeros(3), np.zeros(3), np.zeros(3)       # (how far back each point goes, and that surface's slope there)
        for x, y, r, deep in dents:
            dx, dy = p[:, 0] - x, p[:, 1] - y
            e = deep * np.exp(-(dx * dx + dy * dy) / (r * r))
            z, gx, gy = z - e, gx + 2 * dx / (r * r) * e, gy + 2 * dy / (r * r) * e
        h, w = np.clip((p[:, 1] - mid[1]) / hy, 0, 1), 0.6 + 0.4 * (p[:, 0] - mid[0]) / hx      # (its top bent back)
        z, gx, gy = z - bend * hy * h * h * w, gx - bend * hy * h * h * 0.4 / hx, gy - bend * 2 * h * w
        q, m = p.copy(), n.copy()
        q[:, 2] += z
        m[:, 0] -= n[:, 2] * gx
        m[:, 1] -= n[:, 2] * gy
        made.append((q, m / np.maximum(1e-6, np.linalg.norm(m, axis=1))[:, None], u))
    return _model(made, mat, rename)


def worn_picture(rgba, stage, whole=True):
    """The shield's own picture at a stage of wear: scratches, bullet holes, soot."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    im = Image.fromarray(np.ascontiguousarray(rgba, np.uint8), "RGBA")
    k = max(1, 256 // max(im.size))
    W, H = im.size[0] * k, im.size[1] * k
    alpha = im.getchannel("A").resize((W, H), Image.NEAREST)
    c = im.convert("RGB").resize((W, H), Image.BICUBIC)
    rng = np.random.default_rng(70 + stage)
    soot = Image.fromarray((rng.random((9, 9)) * 255).astype(np.uint8), "L").resize((W, H), Image.BICUBIC)
    dark = 1 - np.clip((np.asarray(soot, float) / 255 - .45) * (.5, .9, 1.3)[stage - 1], 0, .75)
    c = Image.fromarray((np.asarray(c, float) * dark[..., None]).clip(0, 255).astype(np.uint8), "RGB")
    d = ImageDraw.Draw(c)
    s = max(W, H) / 256
    for _ in range((26, 60, 100)[stage - 1]):
        x, y, a, n = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(0, 6.28), rng.uniform(6, 26) * s
        g = int(rng.uniform(150, 215))
        d.line((x, y, x + np.cos(a) * n, y + np.sin(a) * n), fill=(g, g - 6, g - 14) if rng.random() < .6 else (34, 30, 27), width=1)
    for _ in range((14, 30, 46)[stage - 1]):                     # (all over the picture: some land on each face)
        x, y, r = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(2.2, 4.0) * s
        d.ellipse((x - r * 1.7, y - r * 1.7, x + r * 1.7, y + r * 1.7), fill=(176, 170, 160))
        d.ellipse((x - r * 1.3 + 1, y - r * 1.3 + 1, x + r * 1.5, y + r * 1.5), fill=(92, 86, 80))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(10, 9, 8))
    c = c.filter(ImageFilter.GaussianBlur(.4)).convert("RGBA")
    c.putalpha(alpha)
    return np.asarray(c)


def _worn_files(shield, picture, notes):
    """{sv_shield_d1..d3.xmod and their pictures} out of a shield's .xmod bytes. picture(name) -> RGBA or None."""
    import numpy as np
    from .modeladd import _lib
    builder, mod = _lib()[:2]
    tris, mats = builder.triangles_of(mod.read(shield))
    whole = [(np.array([c.position for c in t.corners], float), np.array([c.normal for c in t.corners], float),
              np.array([tuple(c.uv1 or (0, 0)) + (float(t.material),) for c in t.corners], float)) for t in tris]
    out = {}
    names = sorted({t for m in mats for t in m.textures or [] if t})[:4]
    for stage in (1, 2, 3):
        rename = {}
        for i, n in enumerate(names):
            pic = picture(n)
            if pic is not None:
                rename[n] = "sv_shield_d%d_%d" % (stage, i)
                out[rename[n] + ".tex"] = _own_tex(worn_picture(pic, stage))
        out["sv_shield_d%d.xmod" % stage] = damaged(whole, mats, stage, rename)
    return out


# ---------------------------------------------------------------- the HUD's little shield
def icon(face=None):
    """The HUD's shield picture (hud_shield.tex, 64 x 64, see-through round it) as an RGBA image: the shield's own face
    (face: the picture pgj_shield, (64, 64, 4)) with a bright edge and a dark line round it."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    k = 8                                                       # drawn 8 times as large
    S = 64 * k

    # a shield's outline: two flat top corners, sides down to a point (the plate itself, a rounded box, says nothing this small)
    line = [(10, 9), (32, 5), (54, 9)] + [(32 + 22 * (1 - t ** 2.4), 30 + 29 * t) for t in np.linspace(0, 1, 40)]
    line += [(64 - x, y) for x, y in reversed(line[3:-1])]
    base = Image.new("L", (S, S), 0)
    ImageDraw.Draw(base).polygon([(x * k, y * k) for x, y in line], fill=255)

    def shape(grow):
        if not grow:
            return base
        f = ImageFilter.MaxFilter if grow > 0 else ImageFilter.MinFilter
        im = base
        for _ in range(abs(grow) // 4):                         # (9: 4 pixels out or in)
            im = im.filter(f(9))
        return im
    if face is not None:
        f = np.asarray(face, np.uint8)
        h, w = f.shape[:2]
        f = f[int(h * .43):int(h * .99), int(w * .53):int(w * .885), :3]
        metal = Image.fromarray(np.ascontiguousarray(f), "RGB").resize((S, S), Image.BICUBIC)
    else:
        metal = Image.new("RGB", (S, S), (150, 146, 142))
    light = np.linspace(1.45, 1.0, S)[:, None, None]            # a HUD picture is small: brighter than the metal itself
    metal = Image.fromarray((np.asarray(metal, float) * light).clip(0, 255).astype(np.uint8), "RGB")
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste((22, 20, 18, 255), mask=shape(2 * k))
    out.paste((214, 208, 196, 255), mask=shape(0))
    inner = shape(-3 * k)
    out.paste((60, 56, 52, 255), mask=shape(-2 * k))
    out.paste(metal, mask=inner)
    d = ImageDraw.Draw(out)
    for x, y in ((17.5, 15.5), (46.5, 15.5), (32, 50)):
        d.ellipse(((x - 2.2) * k, (y - 2.2) * k, (x + 2.2) * k, (y + 2.2) * k), fill=(48, 45, 42, 255))
        d.ellipse(((x - 1.6) * k, (y - 1.9) * k, (x + 1.2) * k, (y + .9) * k), fill=(226, 220, 208, 255))
    return out.resize((64, 64), Image.LANCZOS)


# ---------------------------------------------------------------- models of the user's own
# (2026-12-27, the user: "Each shield part added should allow for an obj model to be used, as well as the full shield and
# build table"): kept with the perk machines' own models (survival_perk_models.json), one for each of these
OWN = {"shield": ("sv_shield", "The full shield"), "shield_table": ("sv_shield_table", "The build table"),
       "shield_p1": ("sv_shield_p1", "Shield part 1 (the top)"), "shield_p2": ("sv_shield_p2", "Shield part 2 (the lower left)"),
       "shield_p3": ("sv_shield_p3", "Shield part 3 (the lower right)"),
       # (2026-12-28: the shield worn down, the power-up cards, the gatling trap -- power_models.py)
       "shield_d1": ("sv_shield_d1", "Damaged shield 1"), "shield_d2": ("sv_shield_d2", "Damaged shield 2"),
       "shield_d3": ("sv_shield_d3", "Damaged shield 3"),
       "card_insta": ("sv_card_insta", "The Insta-Kill card"), "card_double": ("sv_card_double", "The Double Points card"),
       "card_nuke": ("sv_card_nuke", "The Nuke card"), "card_hammer": ("sv_card_hammer", "The Hammer card"),
       "card_ammo": ("sv_card_ammo", "The Max Ammo card"),
       "trap": ("sv_trap", "The trap's stand"), "trap_gun": ("sv_trap_gun", "The trap's gun"),
       "trap_barrel": ("sv_trap_barrel", "The trap's barrels"),
       # (the mystery box: box_models.py)
       "box": ("sv_box", "The mystery box"), "box_lid": ("sv_box_lid", "The mystery box's lid"),
       "box_off": ("sv_box_off", "The empty mystery box place")}
SHIELD_KINDS = [k for k in OWN if k.startswith("shield")]
OWN_MOST = 10000          # triangles
# (the built-in ones: how far each reaches, x y z; a model much larger or smaller than that is made its size when it is read)
OWN_SIZE = {"shield": (0.81, 0.99, 0.15), "shield_table": (1.56, 0.99, 0.80), "shield_p1": (0.88, 0.15, 0.68),
            "shield_p2": (0.59, 0.15, 0.65), "shield_p3": (0.61, 0.15, 0.67),
            "trap": (1.05, 0.91, 1.0), "trap_gun": (0.43, 1.0, 1.1), "trap_barrel": (0.36, 0.36, 0.82),
            "box": (1.32, 0.66, 0.66), "box_lid": (1.32, 0.12, 0.67), "box_off": (1.9, 0.62, 1.25)}
OWN_SIZE.update({k: OWN_SIZE["shield"] for k in ("shield_d1", "shield_d2", "shield_d3")})
OWN_SIZE.update({k: (1.30, 1.50, 0.01) for k in OWN if k.startswith("card_")})


def own_start(kind, size):
    """(scale, lean) a model of this size (x, y, z) starts with: a part that stands on its edge is laid on its back."""
    big = max(size) or 1.0
    want = max(OWN_SIZE[kind])
    scale = 1.0 if 0.6 <= big / want <= 1.7 else want / big
    flat = kind.startswith("shield_p") and size[2] < 0.5 * min(size[0], size[1])
    return round(scale, 5), -90.0 if flat else 0.0


def _own_tex(rgba):
    """A loose .tex of a picture: 256 a side at most, powers of two, 256 colours."""
    import struct
    import numpy as np
    from PIL import Image
    from .survival import _loose_tex
    h, w = rgba.shape[:2]
    W, H = (min(256, max(16, 2 ** int(round(_log2(n))))) for n in (w, h))
    im = Image.fromarray(np.ascontiguousarray(rgba, np.uint8), "RGBA")
    if (W, H) != (w, h):
        im = im.resize((W, H), Image.LANCZOS)
    return _loose_tex(struct.pack("<7H", W, H, 14, 1, 1, 0, 0) + bytes(1024 + W * H), np.asarray(im, np.uint8))


def _log2(n):
    import math
    return math.log2(max(1, n))


def game_picture(read, name):
    """One of the game's own pictures as an (h, w, 4) array, or None: its .tex, else the Xbox's .xtex."""
    import numpy as np
    from .survival import _tex_rgba
    from .modeladd import _lib
    _lib()                                                      # (the .xtex reader's own folder: not on the path before that)
    for ext in (".tex", ".xtex") if read else ():
        raw = read("SWAT.DAT", name.lower() + ext)
        if not raw:
            continue
        rgba = _tex_rgba(raw) if ext == ".tex" else None
        if rgba is None:
            try:
                from .pckscene import load_image
                rgba = np.asarray(load_image(raw))[::-1].copy()    # (that one turns it over)
            except Exception:                                   # noqa: BLE001
                rgba = None
        if rgba is not None:
            return rgba
    return None


def built_in(name):
    return zlib.decompress(base64.b64decode(_FILES[name]))


def own_files(kind, model, read=None):
    """{file: bytes} of a model of the user's own (survival.perk_models()[kind]) in the built-in one's place: turned (lean
    about x, then turn about the up axis), its size, its middle where the built-in one's is."""
    import base64 as b64
    import math
    import numpy as np
    from . import modeladd as MA
    builder, mod = MA._lib()[:2]
    pay = model.get("payload") or {}
    if pay.get("mesh"):
        tris, mats, pics = MA.from_mesh(pay["mesh"])
    else:
        nat = pay.get("native") or {}
        tris, mats, pics = MA.from_native(nat.get("filename", "model.mod"), b64.b64decode(nat.get("data", "")))
    if not tris:
        raise ValueError("it has no faces")
    if len(tris) > OWN_MOST:
        raise ValueError("%d triangles, at most %d here" % (len(tris), OWN_MOST))
    from . import gun_models as GM
    gun = GM.is_kind(kind)
    stem = GM.stem(kind, read) if gun else OWN[kind][0]
    a = math.radians(float(model.get("turn") or 0.0))
    c, s = math.cos(a), math.sin(a)
    lean = math.radians(float(model.get("lean") or 0.0))
    if not lean and "shield" in kind and str((pay.get("native") or {}).get("filename") or "").lower().startswith(GAME_MODEL[1][:-4]):
        lean = TILT                 # (the game's own: made upright, as the built-in one is)
    R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], float) @ _turn_x(lean)
    P = np.array([[q.position for q in t.corners] for t in tris], float).reshape(-1, 3) @ R.T * float(model.get("scale") or 1.0)
    N = np.array([[q.normal for q in t.corners] for t in tris], float).reshape(-1, 3) @ R.T
    lo, hi = P.min(0), P.max(0)
    at = (lo + hi) / 2
    if gun:                         # (held: its grip in the hand)
        at = GM.spot(read, model, lo, hi)
    elif kind in ("trap_gun", "trap_barrel", "box_lid"):   # (turned about its file's own 0, 0, 0, looking down -z; the lid: its hinge)
        at = np.zeros(3)
    elif kind.startswith("card_"):  # (floats about its middle)
        pass
    elif kind == "shield" or kind.startswith("shield_d"):   # (worn: its middle at the spot, its back where the built-in one's is)
        at[2] = lo[2] + OWN_SIZE[kind][2] / 2
    else:                           # (stands or lies on its spot)
        at[1] = lo[1] - (0.0 if kind in ("shield_table", "trap", "box", "box_off") else 0.01)
    P = P - at
    out, new, by = {}, [], {}
    one = (1.0, 1.0, 1.0, 1.0)
    for k, m in enumerate(mats):
        t = next((x for x in m.textures or [] if x), None)
        # (a .mod / .xmod of the game's own names its pictures, the game has them: 2026-12-28, the user's pgj_bdy_shield.mod
        # came out plain grey)
        if t and t not in pics and game_picture(read, t) is not None:
            new.append(mod.Material(name="own%d" % k, illum=1, ambient=one, diffuse=one, specular=(0.0, 0.0, 0.0, 1.0),
                                    textures=[t], params=[], packets=[]))
            continue
        if t is None or t not in pics:   # (no picture: plain grey)
            t, pic = None, np.full((16, 16, 4), (150, 146, 142, 255), np.uint8)
        else:
            pic = pics[t]
        if t not in by:
            by[t] = "%s_%d" % (stem, len(by))
            out[by[t] + ".tex"] = _own_tex(pic)
        new.append(mod.Material(name="own%d" % k, illum=1, ambient=one, diffuse=one, specular=(0.0, 0.0, 0.0, 1.0),
                                textures=[by[t]], params=[], packets=[]))
    f = lambda v: tuple(float(x) for x in v)                    # noqa: E731
    made = [builder.Triangle(t.material, tuple(builder.Corner(f(P[3 * i + j]), f(N[3 * i + j]), uv1=f(t.corners[j].uv1 or (0, 0)))
                                               for j in range(3))) for i, t in enumerate(tris)]
    used = sorted({t.material for t in made})
    made = [builder.Triangle(used.index(t.material), t.corners) for t in made]
    out[stem + ".xmod"] = mod.write(builder.build(made, [new[k] for k in used]))
    return out


def shown(files, read):
    """{kind: [{positions, normals, uvs, picture}]} of the shield's models as they go into the game, for the 3D editor."""
    import io
    import numpy as np
    from PIL import Image
    from .modeladd import _lib
    from .survival import _tex_rgba
    builder, mod = _lib()[:2]
    pics = {}

    def picture(name):
        if name not in pics:
            raw = files.get(name + ".tex")
            rgba = _tex_rgba(raw) if raw else game_picture(read, name)
            pics[name] = None
            if rgba is not None:
                b = io.BytesIO()
                Image.fromarray(np.ascontiguousarray(rgba), "RGBA").save(b, "PNG")
                pics[name] = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
        return pics[name]
    out = {}
    for kind, (stem, _label) in OWN.items():
        if stem + ".xmod" not in files:
            continue
        tris, mats = builder.triangles_of(mod.read(files[stem + ".xmod"]))
        parts = []
        for k, m in enumerate(mats):
            cs = [c for t in tris if t.material == k for c in t.corners]
            if cs:
                parts.append(dict(positions=[round(float(v), 4) for c in cs for v in c.position],
                                  normals=[round(float(v), 3) for c in cs for v in c.normal],
                                  uvs=[round(float(v), 4) for c in cs for v in (c.uv1 or (0, 0))],
                                  picture=picture(m.textures[0]) if m.textures else None))
        out[kind] = parts
    return out


def put_own(out, kinds, read, own, notes):
    """The models of the user's own (survival.perk_models) over the made ones in `out` -> the kinds put in. One that can't be
    used is said in notes, the built-in one is kept."""
    put = []
    for kind in kinds:
        if (own or {}).get(kind):
            try:
                out.update(own_files(kind, own[kind], read))
                put.append(kind)
            except Exception as ex:                             # noqa: BLE001
                if notes is not None:
                    notes.append("%s: your model %s was left out, the built-in one is used (%s)"
                                 % (OWN[kind][1], own[kind].get("file") or "", ex))
    return put


def files(read=None, own=None, notes=None):
    """{file: bytes} for SWAT.DAT. read(archive, name): the user's own files, the game's shield out of them. own: the models
    of the user's own (survival.perk_models): a full shield of theirs is cut into the parts and worn down as the built-in one,
    unless those are given too."""
    from .survival import _tex_rgba
    out = {n: zlib.decompress(base64.b64decode(d)) for n, d in _FILES.items()}
    raw = next((b for b in (read("SWAT.DAT", n) for n in GAME_MODEL) if b), None) if read else None
    if raw:
        try:
            out.update(game_files(raw))
        except Exception:                                       # noqa: BLE001  (a changed model: the hand-made shield)
            pass
    put = put_own(out, ["shield"], read, own, notes)
    try:
        if put and not str((own["shield"].get("payload", {}).get("native") or {}).get("filename") or "").lower().startswith(GAME_MODEL[1][:-4]):
            out.update(_own_parts(out["sv_shield.xmod"]))
    except Exception as ex:                                     # noqa: BLE001
        if notes is not None:
            notes.append("Your shield could not be cut into parts, the built-in parts are used (%s)" % ex)
    pics = {}

    def picture(n):
        if n not in pics:
            pics[n] = _tex_rgba(out[n + ".tex"]) if n + ".tex" in out else game_picture(read, n)
        return pics[n]
    try:
        out.update(_worn_files(out["sv_shield.xmod"], picture, notes))
    except Exception as ex:                                     # noqa: BLE001
        if notes is not None:
            notes.append("The damaged shields were not made: the whole one is shown all along (%s)" % ex)
    put_own(out, [k for k in SHIELD_KINDS if k != "shield"], read, own, notes)
    return out


def _own_parts(shield):
    import numpy as np
    from .modeladd import _lib
    builder, mod = _lib()[:2]
    tris, mats = builder.triangles_of(mod.read(shield))
    return _in_three([(np.array([c.position for c in t.corners], float), np.array([c.normal for c in t.corners], float),
                       np.array([tuple(c.uv1 or (0, 0)) + (float(t.material),) for c in t.corners], float)) for t in tris], mats)
