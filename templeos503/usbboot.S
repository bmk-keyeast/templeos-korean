# USB boot loader for TempleOS 5.03 (public domain).
# TempleOS has no USB driver, so everything is read through the BIOS into a RAM
# disk first; the kernel then boots with drive B: at sys_boot_blk (EBX).
# LBA 0: MBR.  LBA 1..8: stage 2 (runs at 0x8000:0).  LBA 2048: RedSea image.
	.code16
	.text
	.globl _start
_start:	cli
	xor	%ax,%ax
	mov	%ax,%ds
	mov	%ax,%ss
	mov	$0x7C00,%sp
	sti
	cld
	mov	$5,%di
1:	mov	$0x42,%ah
	mov	$(mdap-_start+0x7C00),%si
	push	%dx
	push	%di
	int	$0x13
	pop	%di
	pop	%dx
	jnc	2f
	xor	%ax,%ax
	push	%dx
	int	$0x13
	pop	%dx
	dec	%di
	jnz	1b
	mov	$(mmsg-_start+0x7C00),%si
3:	lodsb
	test	%al,%al
	jz	4f
	mov	$0x0E,%ah
	mov	$7,%bx
	int	$0x10
	jmp	3b
4:	hlt
	jmp	4b
2:	ljmp	$0x8000,$0
mmsg:	.asciz	"USB read error (stage 1)"
	.balign	4
mdap:	.byte	16,0
	.word	8,0,0x8000
	.quad	1
	.org	446
	.space	64			# partition table, filled by build.py
	.word	0xAA55

# ---------------------------------------------------------------- stage 2
s2:	jmp	main
	.org	512+8
p_lba:	.long	0			# patched by build.py
p_used:	.long	0			# sectors to load
p_total:.long	0			# RAM disk sectors
p_koff:	.long	0			# kernel byte offset in image
p_ksize:.long	0
p_sum:	.long	0			# 32-bit dword sum of the loaded part
#define V(x) ((x)-s2)
	.set	BUFSEG,0x1000
	.set	CHUNK,64

main:	cli
	mov	%cs,%ax
	mov	%ax,%ds
	mov	%ax,%es
	mov	%ax,%ss
	mov	$0xFFF0,%sp
	sti
	cld
	mov	%dl,V(drive)
	mov	$V(m_hi),%si
	call	puts
	mov	$0x80000000,%eax
	cpuid
	cmp	$0x80000001,%eax
	mov	$V(e_cpu),%si
	jb	fail
	mov	$0x80000001,%eax
	cpuid
	bt	$29,%edx
	mov	$V(e_cpu),%si
	jnc	fail
	mov	$0x2401,%ax		# A20 on
	int	$0x15
	in	$0x92,%al
	or	$2,%al
	and	$0xFE,%al
	out	%al,$0x92

# Highest usable region below 4 GB that can hold the RAM disk at its top.
	xor	%ebx,%ebx
	movl	$0,V(dst)
1:	mov	$0xE820,%eax
	mov	$20,%ecx
	mov	$0x534D4150,%edx
	mov	$V(ebuf),%di
	push	%ds
	pop	%es
	int	$0x15
	jc	5f
	cmp	$0x534D4150,%eax
	jne	5f
	cmpl	$1,V(ebuf+16)
	jne	4f
	cmpl	$0,V(ebuf+4)
	jne	4f
	mov	V(ebuf),%eax
	add	V(ebuf+8),%eax
	mov	V(ebuf+12),%edx
	adc	$0,%edx
	jz	2f
	mov	$0xFFFFF000,%eax
2:	mov	p_total-s2,%ecx
	shl	$9,%ecx
	sub	%ecx,%eax
	jc	4f
	and	$0xFFFFF000,%eax
	cmp	V(ebuf),%eax
	jb	4f
	cmp	$0x10000000,%eax	# keep >=256 MB for the OS
	jb	4f
	cmp	V(dst),%eax
	jbe	4f
	mov	%eax,V(dst)
4:	test	%ebx,%ebx
	jnz	1b
5:	cmpl	$0,V(dst)
	mov	$V(e_mem),%si
	je	fail

# Load.
	mov	V(dst),%edi
	mov	%edi,V(cur)
	mov	p_lba-s2,%eax
	mov	%eax,V(dap+8)
	mov	p_used-s2,%eax
	mov	%eax,V(left)
6:	mov	V(left),%eax
	test	%eax,%eax
	jz	8f
	cmp	$CHUNK,%eax
	jbe	7f
	mov	$CHUNK,%eax
7:	mov	%ax,V(n)
	call	rdblk
	movzwl	V(n),%ecx
	add	%ecx,V(dap+8)
	sub	%ecx,V(left)
	shl	$7,%ecx
	mov	$BUFSEG*16,%esi
	mov	V(cur),%edi
	call	copy
	mov	%edi,%cs:V(cur)
	incw	V(tick)
	testw	$15,V(tick)
	jnz	6b
	mov	$'.',%al
	call	putc
	jmp	6b

# Verify, then zero the free part.
8:	call	flat
	mov	%cs:V(dst),%esi
	mov	%cs:p_used-s2,%ecx
	shl	$7,%ecx
	xor	%ebx,%ebx
9:	mov	(%esi),%eax
	add	%eax,%ebx
	add	$4,%esi
	dec	%ecx
	jnz	9b
	mov	%esi,%edi
	mov	%cs:p_total-s2,%ecx
	sub	%cs:p_used-s2,%ecx
	shl	$7,%ecx
	xor	%eax,%eax
	addr32 rep stosl
	call	unflat
	cmp	p_sum-s2,%ebx
	mov	$V(e_sum),%si
	jne	fail
	mov	$V(m_ok),%si
	call	puts

# Hide the RAM disk from the memory map the kernel is about to ask for.
	cli
	xor	%ax,%ax
	mov	%ax,%fs
	mov	%fs:0x15*4,%eax
	mov	%eax,V(old15)
	movw	$V(int15),%fs:0x15*4
	mov	%cs,%fs:0x15*4+2
	sti

# Kernel to 0x7C00 and go.
	mov	V(dst),%esi
	add	p_koff-s2,%esi
	mov	$0x7C00,%edi
	mov	p_ksize-s2,%ecx
	add	$3,%ecx
	shr	$2,%ecx
	call	copy
	mov	V(dst),%ebx		# -> sys_boot_blk
	xor	%esi,%esi		# the kernel loads SI/DI, then uses [ESI]
	xor	%edi,%edi
	xor	%ecx,%ecx
	xor	%edx,%edx
	xor	%ebp,%ebp
	mov	$2,%eax			# BOOT_SRC_RAM
	ljmp	$0x7C0,$0

rdblk:	movw	$6,V(tries)
1:	mov	V(n),%ax
	mov	%ax,V(dap+2)
	mov	$0x42,%ah
	mov	V(drive),%dl
	mov	$V(dap),%si
	int	$0x13
	push	%cs
	pop	%ds
	jnc	2f
	xor	%ax,%ax
	mov	V(drive),%dl
	int	$0x13
	decw	V(tries)
	jnz	1b
	mov	$V(e_rd),%si
	jmp	fail
2:	ret

# copy ECX dwords, linear ESI -> linear EDI
copy:	call	flat
	addr32 rep movsl
unflat:	push	%cs
	pop	%ds
	push	%cs
	pop	%es
	sti
	ret
# DS=ES=0 with 4 GB limits.  Redone for every copy: BIOS calls may reset them.
flat:	cli
	push	%eax
	lgdtl	%cs:V(gdtr)
	mov	%cr0,%eax
	or	$1,%al
	mov	%eax,%cr0
	mov	$8,%ax
	mov	%ax,%ds
	mov	%ax,%es
	mov	%cr0,%eax
	and	$0xFE,%al
	mov	%eax,%cr0
	xor	%ax,%ax
	mov	%ax,%ds
	mov	%ax,%es
	pop	%eax
	ret

int15:	cmp	$0xE820,%ax
	je	1f
	cmp	$0xE801,%ax
	je	3f
	ljmp	*%cs:V(old15)
1:	pushf
	lcall	*%cs:V(old15)
	jc	2f
	push	%eax
	push	%edx
	mov	%cs:V(dst),%eax
	cmpl	$0,%es:4(%di)
	je	8f
	cmpl	$1,%es:16(%di)		# above 4 GB: keep RAM only if the code heap
	jne	9f			# (up to 2 GB) cannot reach the RAM disk
	cmp	$0x80000000,%eax
	jae	6f
9:	movl	$0xFFFFF000,%es:(%di)	# otherwise report a dummy reserved page;
	movl	$0,%es:4(%di)		# 5.03 hangs mapping e.g. QEMU's 1 TB hole
	movl	$0x1000,%es:8(%di)
	movl	$0,%es:12(%di)
	movl	$2,%es:16(%di)
	jmp	6f
8:	cmpl	$1,%es:16(%di)
	jne	6f
5:	mov	%es:(%di),%edx
	cmp	%eax,%edx
	jae	6f
	add	%es:8(%di),%edx
	jc	7f
	cmp	%eax,%edx
	jbe	6f
7:	sub	%es:(%di),%eax
	mov	%eax,%es:8(%di)
	movl	$0,%es:12(%di)
6:	pop	%edx
	pop	%eax
	clc
2:	sti
	lret	$2
3:	push	%eax
	mov	%cs:V(dst),%edx
	sub	$0x1000000,%edx
	shr	$16,%edx
	pop	%eax
	mov	$0x3C00,%ax
	mov	%ax,%cx
	mov	%dx,%bx
	clc
	sti
	lret	$2

putc:	mov	$0x0E,%ah
	mov	$7,%bx
	int	$0x10
	ret
puts:	lodsb
	test	%al,%al
	jz	1f
	call	putc
	jmp	puts
1:	ret
fail:	push	%cs
	pop	%ds
	call	puts
1:	hlt
	jmp	1b

m_hi:	.asciz	"TempleOS-Korean V5.03\r\nLoading to RAM (USB can be removed afterwards)\r\n"
m_ok:	.asciz	" OK\r\n"
e_cpu:	.asciz	"64-bit CPU required."
e_mem:	.asciz	"Not enough RAM (512 MB required)."
e_rd:	.asciz	"\r\nUSB read error. Try another port."
e_sum:	.asciz	"\r\nChecksum error: rewrite the USB stick."
	.balign	8
gdt:	.quad	0
	.quad	0x00CF92000000FFFF
gdtr:	.word	15
	.long	0x80000+gdt-s2
	.balign	4
dap:	.byte	16,0
	.word	0,0,BUFSEG
	.quad	0
drive:	.byte	0
	.balign	4
dst:	.long	0
cur:	.long	0
left:	.long	0
old15:	.long	0
n:	.word	0
tick:	.word	0
tries:	.word	0
	.balign	4
ebuf:	.space	24
	.org	512*9
