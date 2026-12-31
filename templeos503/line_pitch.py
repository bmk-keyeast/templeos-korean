"""Text row pitch 8 -> 10 px, glyphs stay full 8x8 (rows 1..8 of each 10 px row).

A Hangul glyph inks all 8 rows, so with the stock 8 px pitch two Korean lines
touch.  640x480 stays; 480/10 = 48 text rows instead of 60.  Every edit is an
exact-match replacement with an expected count, so a source mismatch fails.
"""
P10 = b'\tIMUL2\tRAX,6554\t//floor(RAX/FONT_HEIGHT), FONT_HEIGHT==10\n\tADD\tRAX,3277\n\tSAR\tRAX,16\n'

EXT = b'''U0 GrPutLineExt(I64 cur_ch,U8 *dst,I64 w1)
{//Box/blk chars: repeat first and last scan line into the row gap,
//so window borders stay connected.
  I64 save=text.font[0],g=text.font[cur_ch&0xFF];
  text.font[0]=g&0xFF;
  GrRopEquU8NoClipping(cur_ch&0xF00,dst,w1);
  text.font[0]=g&0xFF00000000000000;
  GrRopEquU8NoClipping(cur_ch&0xF00,dst+2*w1,w1);
  text.font[0]=save;
}

U0 GrPutUnderline(I64 cur_ch,U8 *dst,I64 w1)
{//Underline goes in the row gap (scan line 9), clear of the glyph.
  I64 save=text.font[0];
  text.font[0]=0xFF00000000000000;
  GrRopEquU8NoClipping(cur_ch&0xF00,dst+2*w1,w1);
  text.font[0]=save;
}

'''

EDITS = {
'/Kernel/KernelA.HH': [(b'#define FONT_HEIGHT\t8', b'#define FONT_HEIGHT\t10', 1)],
'/Kernel/Display.HC': [
    (b'text.raw_scrn_image+GR_WIDTH*FONT_HEIGHT>>3', b'text.raw_scrn_image+(GR_WIDTH*FONT_HEIGHT)>>3', 1),
    (b'GR_WIDTH*(GR_HEIGHT-FONT_HEIGHT)>>3', b'(GR_WIDTH*(GR_HEIGHT-FONT_HEIGHT))>>3', 2),
    (b'\t      GR_WIDTH*FONT_HEIGHT>>3);', b'\t      (GR_WIDTH*FONT_HEIGHT)>>3);', 1),
    (b'ptr=ptr1=col+row*GR_WIDTH*FONT_HEIGHT>>3;', b'ptr=ptr1=col+((row*FONT_HEIGHT+1)*GR_WIDTH)>>3;', 1),
    (b'for (i=0;i<FONT_HEIGHT;i++) {', b'for (i=0;i<8;i++) {', 1)],
'/Adam/Gr/GrTextBase.HC': [(b'\tSAR\tRAX,3\n', P10, 4)],
'/Adam/Gr/GrAsm.HC': [
    (b'#assert FONT_WIDTH==FONT_HEIGHT==8', b'#assert FONT_WIDTH==8', 1),
    (b'\tSAR\tRCX,3\n', b'\tIMUL2\tRCX,6554\t//RCX/FONT_HEIGHT, FONT_HEIGHT==10\n\tSAR\tRCX,16\n', 1)],
'/Adam/Gr/GrBitMap.HC': [
    (b'(j+y)&7==7', b'(j+y)%FONT_HEIGHT==FONT_HEIGHT-1', None),
    (b'  h2=FONT_HEIGHT;\n', b'  h2=8;\n', 1),
    (b'text.font(U8 *)[FONT_HEIGHT*ch+h1]', b'text.font(U8 *)[8*ch+h1]', 1)],
'/Adam/DolDoc/DocRecalcLib.HC': [
    (b'#assert FONT_WIDTH==FONT_HEIGHT\n', b'', 1),
    (b'return (SqrI64(doc->x-x)+SqrI64(doc->y-y))*FONT_WIDTH*FONT_WIDTH;',
     b'return SqrI64((doc->x-x)*FONT_WIDTH)+SqrI64((doc->y-y)*FONT_HEIGHT);', 1)],
'/Adam/WinMgr.HC': [(b'task->scroll_y=(ms.pos.y-y)&~7;', b'task->scroll_y=(ms.pos.y-y)/FONT_HEIGHT*FONT_HEIGHT;', 1)],
'/Demo/Graphics/FontEd.HC': [
    (b'256*FONT_HEIGHT', b'256*8', 1), (b'for (i=0;i<FONT_HEIGHT;i++)', b'for (i=0;i<8;i++)', 1),
    (b'0<=k<FONT_WIDTH*FONT_HEIGHT', b'0<=k<FONT_WIDTH*8', 1)],
'/Demo/Games/CharDemo.HC': [(b'y=scrn_pix_y>>3;', b'y=scrn_pix_y/FONT_HEIGHT;', 1),
    (b'gr.pan_text_y=7-scrn_pix_y&7;', b'gr.pan_text_y=FONT_HEIGHT-1-scrn_pix_y%FONT_HEIGHT;', 1)],
'/Adam/Gr/GrScrn.HC': [
    (b'w2=-7*w1+8,w3=7*w1,w4=0;', b'w2=(1-FONT_HEIGHT)*w1+8,w3=(FONT_HEIGHT-1)*w1,w4=0;', 1),
    (b'      MOV\tU64 [RSI],R13\n      dst(U8 *)+=w2;',
     b'      MOV\tU64 [RSI],R13\n      ADD\tRSI,R12\n' * 2 + b'      MOV\tU64 [RSI],R13\n      dst(U8 *)+=w2;', 1),
    (b'ClampI64(gr.pan_text_y,-7,7)', b'ClampI64(gr.pan_text_y,1-FONT_HEIGHT,FONT_HEIGHT-1)', 2),
    (b'w1=gr.dc2->width_internal,w2=7*w1,w4=0,', b'w1=gr.dc2->width_internal,w2=(FONT_HEIGHT-1)*w1,w4=0,', 1),
    (b'U0 GrPutKRCell(', EXT + b'U0 GrPutKRCell(', 1),
    (b'GrPutKRCell(src-gr.text_base-1,cur_ch,dst,w1,', b'GrPutKRCell(src-gr.text_base-1,cur_ch,dst(U8 *)+w1,w1,', 1),
    (b'\ti=w1*i+j;\n', b'\ti=w1*(i+1)+j;\n', 1),
    (b'\tif (dst_start<=dst(U8 *)+i<dst_end)\n\t  GrRopEquU8NoClipping(cur_ch&(ATTRF_UNDERLINE+0xFFF),dst(U8 *)+i,w1);',
     b'\tif (dst_start<=dst(U8 *)+i<dst_end)\n\t  GrRopEquU8NoClipping(cur_ch&0xFFF,dst(U8 *)+i,w1);\n'
     b'\tif (cur_ch&ATTRF_UNDERLINE && dst_start<=dst(U8 *)+i-w1 && dst(U8 *)+i+w1<dst_end)\n\t  GrPutUnderline(cur_ch,dst(U8 *)+i-w1,w1);', 1),
    (b'      } else\n\tGrRopEquU8NoClipping(cur_ch&(ATTRF_UNDERLINE+0xFFF),dst,w1);',
     b'      } else {\n\tGrRopEquU8NoClipping(cur_ch&0xFFF,dst(U8 *)+w1,w1);\n'
     b'\tif (2<=cur_ch&0xFF<=0xD || 0xB0<=cur_ch&0xFF<=0xDF)\n\t  GrPutLineExt(cur_ch,dst,w1);\n'
     b'\tif (cur_ch&ATTRF_UNDERLINE)\n\t  GrPutUnderline(cur_ch,dst,w1);\n      }', 1),
    (b'GrRopEquU8NoClipping((cur_ch&0xF00)|(cur_ch&ATTRF_UNDERLINE),p,w1);',
     b'GrRopEquU8NoClipping(cur_ch&0xF00,p,w1);', 1),
    (b'    text.font[0]=save;\n  }\n}\n\nU0 GrUpdateTextFG', b'    text.font[0]=save;\n    if (cur_ch&ATTRF_UNDERLINE && dst_start<=p-w1 && p+w1<dst_end)\n      GrPutUnderline(cur_ch,p-w1,w1);\n  }\n}\n\nU0 GrUpdateTextFG', 1)],
}

def apply(read, write):
    for path, edits in EDITS.items():
        d = read(path)
        for old, new, n in edits:
            c = d.count(old)
            if c == 0 or (n is not None and c != n):
                raise SystemExit('line_pitch: %s: %r found %d, want %s' % (path, old[:60], c, n))
            d = d.replace(old, new)
        write(path, d)
        print('  pitch', path)
