def mean(nums):
    """返回列表平均值。"""
    if not nums:
        return 0  # BUG：空列表应该抛 ValueError
    return sum(nums) / len(nums)
