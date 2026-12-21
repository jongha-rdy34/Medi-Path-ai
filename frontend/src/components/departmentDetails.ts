// Department icon and typical reasons to visit, shared by the home cards and the department card.
// Typical reasons to visit, in plain words (guidance only, not a diagnosis). Icons: 24px strokes.
export const DEPARTMENT_DETAILS: Record<string, { desc: string; icon: string }> = {
  '01': { desc: '감기, 만성 질환, 위장 장애, 종합 검진', icon: 'M6 3v6a4 4 0 0 0 8 0V3M10 13v3a5 5 0 0 0 10 0v-2M20 12a2 2 0 1 0 0-.01' },
  '13': { desc: '기침, 비염, 인후통, 편도선염', icon: 'M7 9a5 5 0 1 1 10 0c0 3-3 4-3 7a3 3 0 0 1-6 0M10 9a2 2 0 1 1 4 0' },
  '05': { desc: '관절, 척추 통증, 골절, 물리치료', icon: 'M7 4a2 2 0 1 0-2 3l12 12a2 2 0 1 0 2-3L7 4z' },
  '11': { desc: '영유아 검진, 소아 발열, 예방접종', icon: 'M12 4a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM9.5 10h.01M14.5 10h.01M10 13c1 .8 3 .8 4 0M6 21c1-3 3.5-4.5 6-4.5s5 1.5 6 4.5' },
  '14': { desc: '여드름, 아토피, 알레르기', icon: 'M4 16c2-2 4-2 6 0s4 2 6 0 3-2 4-1M4 11c2-2 4-2 6 0s4 2 6 0 3-2 4-1' },
  '12': { desc: '시력 저하, 안구건조증, 결막염', icon: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z' },
  '10': { desc: '여성 건강, 산전 검사, 검진', icon: 'M12 2.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM9 21v-6l-1-3a4 4 0 0 1 4-4c2 0 3 1 4 3 1.5 3 .5 6-3 6M12 21v-4' },
  '15': { desc: '배뇨 불편, 신장, 전립선 검사', icon: 'M12 3 5 6v5c0 4.5 3 8 7 10 4-2 7-5.5 7-10V6l-7-3zM12 9v5M9.5 11.5h5' },
  '02': { desc: '두통, 어지럼증, 손발 저림', icon: 'M9 4a3 3 0 0 0-3 3 3 3 0 0 0-2 5 3 3 0 0 0 2 5 3 3 0 0 0 6 1V5a3 3 0 0 0-3-1zM15 4a3 3 0 0 1 3 3 3 3 0 0 1 2 5 3 3 0 0 1-2 5 3 3 0 0 1-6 1' },
  '03': { desc: '스트레스, 불면증, 우울감', icon: 'M12 20s-8-4.5-8-10a4.5 4.5 0 0 1 8-2.8A4.5 4.5 0 0 1 20 10c0 5.5-8 10-8 10z' },
}

/** Generic medical cross for departments without their own icon. */
export const DEFAULT_ICON = 'M9 3h6v6h6v6h-6v6H9v-6H3V9h6z'
